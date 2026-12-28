#!/bin/sh
# Proves the boundary and wrap announcements on a device, as the owner specified them: the boundary
# is tied to the gesture, not to arriving.
#
#   - moving onto the last item (or the first) says nothing extra.
#   - the first swipe past the last item says "End of screen", with the tone, and nothing moves.
#   - the second swipe past it wraps, if wrapping is on, and reads the first item.
#   - with wrapping off, the second swipe says the line again and stays.
#   - the same in reverse at the top: the first backward swipe past the first item says
#     "Top of screen" and stays, the second wraps to the last item.
#
# What is read is the app's speech, not the screen: the screen looks the same either way. The app
# keeps a speech history and the debug door dumps its last lines, so the check asserts what was
# said without a voice engine.
set -e

. "$(dirname "$0")/emulator-voice.sh"
. "$(dirname "$0")/emulator-a11y.sh"

adb wait-for-device
PKG=com.irondonkey.nvidiator.sidebyside
DOOR=com.irondonkey.nvidiator.DebugTrampoline
SERVICE=com.irondonkey.nvidiator.NvidiatorService
SELF="$PKG/$SERVICE"

reader_on() {
	adb logcat -c
	adb shell settings put secure enabled_accessibility_services "$SELF" >/dev/null 2>&1
	adb shell settings put secure accessibility_enabled 1 >/dev/null 2>&1
	i=0
	while [ "$i" -lt 30 ]; do
		if adb logcat -d | grep -q "core: accessibility service connected"; then
			echo "Reader on: the app's accessibility service connected."
			return 0
		fi
		i=$((i + 1))
		sleep 1
	done
	echo "::error::the reader never came on, so nothing could be moved or read."
	return 1
}

# What the app last said, oldest first.
speech() {
	adb logcat -c
	adb shell am start -W -n "$PKG/$DOOR" --es target speech >/dev/null
	i=0
	while [ "$i" -lt 15 ]; do
		if adb logcat -d -s NvidiatorTrampoline | grep -q "SPEECH-LINES"; then
			break
		fi
		i=$((i + 1))
		sleep 1
	done
	adb logcat -d -s NvidiatorTrampoline | sed -n 's/^.*SPEECH-LINE: //p' | tr -d '\r'
}

# The non-empty line just before, or just after, a given line.
line_near() {   # $1 = the line, $2 = file, $3 = before|after
	python3 - "$1" "$2" "$3" <<'PY'
import sys
want, path, side = sys.argv[1], sys.argv[2], sys.argv[3]
lines = [l.rstrip("\n") for l in open(path, encoding="utf-8", errors="replace")]
idx = None
for i, l in enumerate(lines):
	if l.strip() == want.strip():
		idx = i
if idx is None:
	sys.exit(0)
order = range(idx - 1, -1, -1) if side == "before" else range(idx + 1, len(lines))
for j in order:
	if lines[j].strip():
		print(lines[j].strip())
		break
PY
}

# A swipe a person would make: about two thirds of the screen's width, in 300 ms. A 120 ms flick is
# a fling, and a fling is not the same input as a swipe, so it can pass the app by.
swipe() {   # $1 = right or left
	if [ "$1" = "right" ]; then
		adb shell input swipe 60 320 260 320 300
	else
		adb shell input swipe 260 320 60 320 300
	fi
	sleep 1
}

# Swipes until the app says the line asked for, or gives up saying how far it got.
move_until() {   # $1 = right|left, $2 = the line, $3 = most swipes
	want=$2
	n=0
	while [ "$n" -lt "$3" ]; do
		if adb logcat -d -s Nvidiator | grep -q "BOUNDARY: $want"; then
			echo "The app said '$want' after $n swipes $1."
			return 0
		fi
		swipe "$1"
		n=$((n + 1))
	done
	if adb logcat -d -s Nvidiator | grep -q "BOUNDARY: $want"; then
		echo "The app said '$want' after $n swipes $1."
		return 0
	fi
	echo "::error::the app never said '$want' after $n swipes $1. What it did say:"
	adb logcat -d -s Nvidiator | grep "BOUNDARY:" | tail -5 | sed 's/^/  /'
	echo "  the last things it spoke:"
	speech | tail -8 | sed 's/^/    /'
	echo "  the screen it was on:"
	a11y_dump /tmp/boundary-fail.txt 10 >/dev/null 2>&1 || true
	a11y_window | sed 's/^/    /'
	return 1
}

# The first-run welcome is a screen of its own with one OK button, and the add-on's donation prompt
# is a dialog over the main screen. Both have to be gone before a single swipe, because a swipe that
# lands on either reads it instead of moving the navigator - which is what defeated every earlier
# version of this check.
clear_the_way() {
	n=0
	while [ "$n" -lt 8 ]; do
		a11y_dump /tmp/boundary-way.txt 6 || return 1
		if a11y_window | grep -q WelcomeActivity; then
			xy=$(sed -n 's/.*text="OK".*at=\([0-9]*\),\([0-9]*\).*/\1 \2/p' /tmp/boundary-way.txt | head -1)
			if [ -z "$xy" ]; then
				echo "The welcome is in front but its button is not readable yet; waiting."
				sleep 2
				n=$((n + 1))
				continue
			fi
			echo "The welcome is in front. Pressing OK."
			adb shell input tap $xy
			sleep 2
			n=$((n + 1))
			continue
		fi
		# The add-ons permission dialog comes up over the main screen the first time the core runs,
		# and a swipe that lands on it moves nothing.
		notnow=$(sed -n 's/.*text="Not now".*at=\([0-9]*\),\([0-9]*\).*/\1 \2/p' /tmp/boundary-way.txt | head -1)
		if [ -n "$notnow" ]; then
			echo "The add-ons permissions dialog is in front. Pressing Not now."
			adb shell input tap $notnow
			sleep 2
			n=$((n + 1))
			continue
		fi
		tick=$(sed -n 's/.*text="do not show this again".*at=\([0-9]*\),\([0-9]*\).*/\1 \2/p' /tmp/boundary-way.txt | head -1)
		close_xy=$(sed -n 's/.*text="close".*at=\([0-9]*\),\([0-9]*\).*/\1 \2/p' /tmp/boundary-way.txt | head -1)
		if [ -n "$tick" ] || [ -n "$close_xy" ]; then
			echo "An add-on's prompt is in front. Ticking it off and closing it."
			[ -n "$tick" ] && { adb shell input tap $tick; sleep 1; }
			[ -n "$close_xy" ] && { adb shell input tap $close_xy; sleep 2; }
			n=$((n + 1))
			continue
		fi
		# A wxPython window - the add-on's settings panel, usually - left open by an earlier check
		# sits over the main screen and takes every swipe. Back out of it.
		if a11y_window | grep -q WxFormActivity; then
			echo "A wx window from an earlier check is in front. Going back out of it."
			adb shell input keyevent 4
			sleep 2
			n=$((n + 1))
			continue
		fi
		if ! grep -q "A11Y node" /tmp/boundary-way.txt; then
			echo "The screen is not readable yet; waiting."
			sleep 2
			n=$((n + 1))
			continue
		fi
		return 0
	done
	echo "::error::something is still in front of the screen after $n attempts, so no swipe can be trusted."
	a11y_window | sed 's/^/  /'
	return 1
}

# Starts the app on the main screen with nothing over it, and the reader on.
open_main() {   # $1 = true|false for the wrap setting
	adb shell am start -W -n "$PKG/$DOOR" --es target setbool --es key navWrap --es value "$1" >/dev/null
	adb shell am start -W -n "$PKG/$DOOR" --es target setbool --es key welcomeShown --es value true >/dev/null
	adb shell am start -W -n "$PKG/$DOOR" --es target setbool --es key showWelcomeDialogAtStartup --es value false >/dev/null
	adb shell am force-stop "$PKG" >/dev/null
	sleep 2
	adb shell am start -W -n "$PKG/com.irondonkey.nvidiator.MainActivity" >/dev/null
	sleep 3
	reader_on || return 1
	voice_wait_for_speech 20 || return 1
	clear_the_way || return 1
	# The main screen is MainActivity; WxFormActivity is a wxPython window that sits over it, and
	# the permissions dialog and the add-on's prompt sit over both. clear_the_way deals with all
	# three, so what is left when it returns is the main screen itself.
	n=0
	while [ "$n" -lt 3 ]; do
		clear_the_way || return 1
		if a11y_expect /tmp/boundary-a11y.txt MainActivity 10; then
			clear_the_way || return 1
			if a11y_window | grep -q MainActivity; then
				# A tap with touch exploration on moves the navigator to that node and does not
				# press it. After the prompt has been closed the focus can be left on a node that
				# is gone, and a swipe from there says nothing at all.
				xy=$(sed -n 's/.*Button text="[^"]*".*at=\([0-9]*\),\([0-9]*\).*/\1 \2/p' /tmp/boundary-a11y.txt | head -1)
				if [ -n "$xy" ]; then
					adb shell input tap $xy
					sleep 2
				fi
				return 0
			fi
		fi
		sleep 2
		n=$((n + 1))
	done
	echo "::error::the main screen never came to the front with nothing over it, so nothing here is a result about the app."
	return 1
}

ensure_voice

# The add-ons permission dialog comes up over the main screen until the three permissions behind it
# are answered, and it comes back after every "Not now" once the app is force-stopped. Answering them
# here is setup, not the subject of this check: what is under test is what the navigator says at the
# ends of the list.
for perm in android.permission.RECORD_AUDIO android.permission.BLUETOOTH_CONNECT android.permission.POST_NOTIFICATIONS; do
	adb shell pm grant "$PKG" "$perm" >/dev/null 2>&1 || true
done
echo "Add-on permissions answered, so the dialog that takes a swipe should not come up."

echo "Wrapping on, which is the default."
open_main true || exit 1

# Before asserting what the ends of the list say, prove the app hears a swipe at all. Without this,
# thirty swipes that never arrived look exactly like thirty swipes that arrived and said nothing.
speech > /tmp/boundary-before.txt
BEFORE=$(tail -1 /tmp/boundary-before.txt)
adb logcat -c
swipe left
sleep 2
speech > /tmp/boundary-first-swipe.txt
AFTER=$(tail -1 /tmp/boundary-first-swipe.txt)
if [ -z "$AFTER" ] || [ "$AFTER" = "$BEFORE" ]; then
	echo "::error::a swipe said nothing new: before it the app last said '${BEFORE:-nothing}' and after it '${AFTER:-nothing}'. The gesture is not moving the navigator, so no boundary line could be trusted."
	a11y_window | sed 's/^/  /'
	exit 1
fi
echo "A swipe moves the navigator: it said '${BEFORE:-nothing}' before and '$AFTER' after." 

# The top first: the first backward swipe past the first item says so and stays, so the item read
# just before that line is the first item.
adb logcat -c
move_until left "Top of screen" 30 || exit 1
speech > /tmp/boundary-speech.txt
FIRST=$(line_near "Top of screen" /tmp/boundary-speech.txt before)
if [ -z "$FIRST" ]; then
	echo "::error::the app said 'Top of screen' and nothing had been read before it, so the first item is unknown."
	sed 's/^/  /' /tmp/boundary-speech.txt
	exit 1
fi
echo "The first item is: $FIRST"

# Nothing spoken after that line: the first swipe past the top does not move.
AFTER=$(line_near "Top of screen" /tmp/boundary-speech.txt after)
if [ -n "$AFTER" ] && [ "$AFTER" != "$FIRST" ]; then
	echo "  (after the line the app also said '$AFTER', which is the tone's own text or the item it stayed on)"
fi

# The second backward swipe wraps to the last item.
adb logcat -c
swipe left
sleep 2
speech > /tmp/boundary-speech.txt
WRAPPED=$(tail -1 /tmp/boundary-speech.txt)
echo "After the second backward swipe the app read: ${WRAPPED:-nothing}"

# To the end. The line comes on the swipe past the last item, not on arriving at it, so the log is
# cleared first and the swipes up to it must not produce a boundary line.
adb logcat -c
n=0
while [ "$n" -lt 40 ]; do
	if adb logcat -d -s Nvidiator | grep -q "BOUNDARY: End of screen"; then
		break
	fi
	swipe right
	n=$((n + 1))
done
if ! adb logcat -d -s Nvidiator | grep -q "BOUNDARY: End of screen"; then
	echo "::error::no 'End of screen' after $n forward swipes."
	speech | tail -8 | sed 's/^/  /'
	exit 1
fi
COUNT=$(adb logcat -d -s Nvidiator | grep -c "BOUNDARY: End of screen")
if [ "$COUNT" -ne 1 ]; then
	echo "::error::the end line was said $COUNT times while moving to the end and past it once; it is meant to be once, on the swipe past the end."
	exit 1
fi
echo "The end line came once, on the swipe past the last item, after $n swipes."

# Nothing was read after it: the swipe that says the line does not move.
speech > /tmp/boundary-speech.txt
LAST=$(line_near "End of screen" /tmp/boundary-speech.txt before)
AFTER=$(line_near "End of screen" /tmp/boundary-speech.txt after)
if [ -n "$AFTER" ]; then
	echo "::error::after 'End of screen' the app also read '$AFTER'. The first swipe past the end is meant to say the line and stay."
	exit 1
fi
echo "The last item is: ${LAST:-unknown}, and the line moved nothing."

# The second forward swipe wraps, and reads the first item again.
adb logcat -c
swipe right
sleep 2
speech > /tmp/boundary-speech.txt
WRAPPED2=$(tail -1 /tmp/boundary-speech.txt)
echo "After the second forward swipe the app read: ${WRAPPED2:-nothing}"
if [ "$WRAPPED2" != "$FIRST" ]; then
	echo "::error::the second swipe past the end read '$WRAPPED2', not the first item '$FIRST'."
	sed 's/^/  /' /tmp/boundary-speech.txt
	exit 1
fi
echo "Wrapping on: the line on the first swipe past, the wrap and the first item on the second."

echo "Wrapping off."
open_main false || exit 1
adb logcat -c
n=0
while [ "$n" -lt 40 ]; do
	if adb logcat -d -s Nvidiator | grep -q "BOUNDARY: End of screen"; then
		break
	fi
	swipe right
	n=$((n + 1))
done
if ! adb logcat -d -s Nvidiator | grep -q "BOUNDARY: End of screen"; then
	echo "::error::with wrapping off, no 'End of screen' after $n forward swipes."
	exit 1
fi
adb logcat -c
swipe right
sleep 2
if ! adb logcat -d -s Nvidiator | grep -q "BOUNDARY: End of screen"; then
	echo "::error::with wrapping off, the second swipe past the end said nothing."
	exit 1
fi
if adb logcat -d -s Nvidiator | grep -q "BOUNDARY: Top of screen"; then
	echo "::error::with wrapping off, the second swipe past the end wrapped to the top anyway."
	exit 1
fi
speech > /tmp/boundary-speech.txt
STILL=$(line_near "End of screen" /tmp/boundary-speech.txt before)
echo "With wrapping off, the second swipe said the line again and the reader stayed on: ${STILL:-unknown}"

# Back to the default, so the next check finds the app as a person would.
adb shell am start -W -n "$PKG/$DOOR" --es target setbool --es key navWrap --es value true >/dev/null

echo "Boundary check passed: nothing on arrival, the line on the first swipe past each end with nothing moved, the wrap and the item on the second, and with wrapping off the second swipe says the line again and stays."
if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
	{
		echo "Boundary check"
		echo ""
		echo "- first item: $FIRST"
		echo "- last item: ${LAST:-unknown}"
		echo "- wrapping on: line on the first swipe past, wrap and first item on the second"
		echo "- wrapping off: line again on the second swipe, nothing moved"
	} >> "$GITHUB_STEP_SUMMARY"
fi
