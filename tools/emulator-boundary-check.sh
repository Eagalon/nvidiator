#!/bin/sh
# Proves the boundary and wrap announcements on a device: that arriving at either end of a screen
# says which end it is, that wrapping says which way it wrapped, that neither repeats while the
# person stays where they are, and that turning wrapping off stops at the end instead of wrapping.
#
# The screen is the app's own main screen: a short list of controls with a fixed first and last
# item, which is what a check needs to know where the ends are without guessing.
#
# What is read is the app's speech, not the screen: the boundary lines are speech and the screen
# looks the same either way. The app keeps a speech history, and the debug door dumps its last
# lines, so a check can assert what was said without a voice engine.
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

# What the app last said, newest last. The door dumps its speech history.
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

# The line the app said immediately after a given line, or nothing.
line_after() {   # $1 = the line to look for, $2 = text to search (file)
	python3 - "$1" "$2" <<'PY'
import sys
want, path = sys.argv[1], sys.argv[2]
lines = [l.rstrip("\n") for l in open(path, encoding="utf-8", errors="replace")]
for i, l in enumerate(lines):
	if l.strip() == want.strip():
		for j in range(i + 1, len(lines)):
			if lines[j].strip():
				print(lines[j].strip())
				break
		break
PY
}

swipe() {   # $1 = right or left
	if [ "$1" = "right" ]; then
		adb shell input swipe 60 300 270 300 120
	else
		adb shell input swipe 270 300 60 300 120
	fi
	sleep 1
}

# Moves until the app says the boundary asked for, or gives up saying how far it got.
move_until() {   # $1 = right|left, $2 = the line expected, $3 = most swipes
	want=$2
	n=0
	while [ "$n" -lt "$3" ]; do
		if adb logcat -d -s Nvidiator | grep -q "BOUNDARY: $want"; then
			echo "Reached '$want' after $n swipes."
			return 0
		fi
		swipe "$1"
		n=$((n + 1))
	done
	if adb logcat -d -s Nvidiator | grep -q "BOUNDARY: $want"; then
		echo "Reached '$want' after $n swipes."
		return 0
	fi
	echo "::error::the app never said '$want' after $n swipes $1. What it did say:"
	echo "  boundary lines it did say:"
	adb logcat -d -s Nvidiator | grep "BOUNDARY:" | tail -5 | sed 's/^/    /'
	echo "  the last things it spoke:"
	speech | tail -8 | sed 's/^/    /'
	echo "  the screen it was on:"
	a11y_dump /tmp/boundary-fail.txt 10 >/dev/null 2>&1 || true
	a11y_window | sed 's/^/    /'
	sed -n 's/.*desc="\([^"]*\)".*/    desc: \1/p' /tmp/boundary-fail.txt 2>/dev/null | grep -v 'desc: $' | head -12
	return 1
}

ensure_voice

echo "Opening the main screen, where the first and last items are known."
# A fresh process first, and the reader turned on after it: the check before this one opens an
# add-on's settings panel, and that panel was still the window in front on the first run of this
# check. Force-stopping after the reader is on instead takes the service away with the process and
# leaves the app to clear the platform setting, which is what the second run hit.
adb shell am force-stop "$PKG" >/dev/null
# The first-run welcome is a dialog over the main screen, and on a fresh install it is what the
# swipes go to. Its own preference says it has been seen, which is what pressing OK writes, and the
# door can set it before the app starts.
adb shell am start -W -n "$PKG/$DOOR" --es target setbool --es key welcomeShown --es value true >/dev/null
# Two preferences decide it: the welcome has been seen, and NVDA's own "show at startup" checkbox,
# which a previous run may have left ticked. Both are set.
adb shell am start -W -n "$PKG/$DOOR" --es target setbool --es key showWelcomeDialogAtStartup --es value false >/dev/null
sleep 1
adb shell am start -W -n "$PKG/com.irondonkey.nvidiator.MainActivity" >/dev/null
sleep 3
reader_on || exit 1
voice_wait_for_speech 20 || exit 1

# An add-on that prompts for a donation does it when it loads, which is at every start, so the
# prompt is the window in front of the main screen until it is dismissed. Tick "do not show this
# again" and close it, the way a person would, and then read the screen the check came for.
dismiss_prompt() {
	n=0
	while [ "$n" -lt 8 ]; do
		if ! a11y_window | grep -q WxFormActivity; then
			return 0
		fi
		# The window is up before its controls are: on the run at e5774bb the tree held six nodes
		# and no descriptions, so there was nothing to tap and the check moved on to read a screen
		# that was not the one it expected. Wait for the controls, then tap them.
		a11y_dump /tmp/boundary-prompt.txt 20 || return 1
		tick=$(sed -n 's/.*text="do not show this again".*at=\([0-9]*\),\([0-9]*\).*/\1 \2/p' /tmp/boundary-prompt.txt | head -1)
		close_xy=$(sed -n 's/.*text="close".*at=\([0-9]*\),\([0-9]*\).*/\1 \2/p' /tmp/boundary-prompt.txt | head -1)
		if [ -z "$tick" ] && [ -z "$close_xy" ]; then
			echo "The add-on's prompt is in front but its controls are not readable yet; waiting."
			sleep 2
			n=$((n + 1))
			continue
		fi
		echo "An add-on's prompt is in front. Ticking it off and closing it."
		[ -n "$tick" ] && { adb shell input tap $tick; sleep 1; }
		[ -n "$close_xy" ] && { adb shell input tap $close_xy; sleep 2; }
		n=$((n + 1))
	done
	if a11y_window | grep -q WxFormActivity; then
		echo "::error::an add-on's prompt is in front of the main screen and its controls could not be read, so the screen this check came for is not the one it would read. What was on it:"
		sed 's/^/  /' /tmp/boundary-prompt.txt | head -12
		return 1
	fi
	return 0
}
# The main screen, with an add-on's start-up prompt dismissed if it turns up first. The prompt
# appears a second or two after the app starts, so looking for it once, before it exists, is how the
# run at aef99fd read the prompt instead of the screen.
# The welcome is a screen of its own with one OK button; if it is in front, it is dismissed.
dismiss_welcome() {
	if a11y_window | grep -q WelcomeActivity; then
		a11y_dump /tmp/boundary-welcome.txt 20 || return 1
		xy=$(sed -n 's/.*text="OK".*at=\([0-9]*\),\([0-9]*\).*/\1 \2/p' /tmp/boundary-welcome.txt | head -1)
		if [ -n "$xy" ]; then
			echo "The welcome screen is in front. Pressing OK."
			adb shell input tap $xy
			sleep 2
		fi
	fi
	return 0
}

expect_main() {
	n=0
	while [ "$n" -lt 5 ]; do
		dismiss_welcome || return 1
		dismiss_prompt || return 1
		if a11y_expect /tmp/boundary-a11y.txt MainActivity 20; then
			return 0
		fi
		echo "Not the main screen yet; looking again in two seconds."
		sleep 2
		n=$((n + 1))
	done
	echo "::error::the main screen never came to the front, so nothing here is a result about the app."
	return 1
}
expect_main || exit 1

# Wrapping on, which is the default: the app has to be in that state, and saying so is cheaper than
# assuming it.
adb shell am start -W -n "$PKG/$DOOR" --es target setbool --es key navWrap --es value true >/dev/null
adb shell am force-stop "$PKG" >/dev/null
sleep 2
adb shell am start -W -n "$PKG/com.irondonkey.nvidiator.MainActivity" >/dev/null
sleep 3
reader_on || exit 1
voice_wait_for_speech 20 || exit 1
expect_main || exit 1

# The top first: moving back until the app says so, then the first item is whatever it said next.
adb logcat -c
move_until left "Top of screen" 30 || exit 1
speech > /tmp/boundary-speech.txt
FIRST=$(line_after "Top of screen" /tmp/boundary-speech.txt)
if [ -z "$FIRST" ]; then
	echo "::error::the app said 'Top of screen' and then nothing, so the first item was never read."
	sed 's/^/  /' /tmp/boundary-speech.txt
	exit 1
fi
echo "The first item is: $FIRST"

# To the end: the boundary has to be said on arriving there, not on the swipe past it.
adb logcat -c
move_until right "End of screen" 40 || exit 1
speech > /tmp/boundary-speech.txt
LAST=$(line_after "End of screen" /tmp/boundary-speech.txt)
echo "The last item is: ${LAST:-unknown}"

# One more forward swipe: the wrap line, then the first item again.
adb logcat -c
swipe right
i=0
while [ "$i" -lt 10 ]; do
	if adb logcat -d -s Nvidiator | grep -q "BOUNDARY: Top of screen"; then
		break
	fi
	i=$((i + 1))
	sleep 1
done
if ! adb logcat -d -s Nvidiator | grep -q "BOUNDARY: Top of screen"; then
	echo "::error::the forward swipe past the last item did not say 'Top of screen'. What the app said:"
	adb logcat -d -s Nvidiator | grep "BOUNDARY:" | tail -5 | sed 's/^/  /'
	exit 1
fi
speech > /tmp/boundary-speech.txt
AFTER=$(line_after "Top of screen" /tmp/boundary-speech.txt)
echo "After the wrap the app said: ${AFTER:-nothing}"
if [ "$AFTER" != "$FIRST" ]; then
	echo "::error::after wrapping to the top the app read '$AFTER', not the first item '$FIRST'."
	sed 's/^/  /' /tmp/boundary-speech.txt
	exit 1
fi
echo "Wrapping on: the wrap said which end it went to and then read the first item."

# Sitting at the end must not say it again. The line is said once per visit: it is set when the
# navigator arrives by moving and cleared when it leaves, so nothing that re-reads the focused item
# can repeat it. What a check can see from outside is that it does not repeat by itself.
adb logcat -c
sleep 3
if adb logcat -d -s Nvidiator | grep -q "BOUNDARY:"; then
	echo "::error::the boundary line repeated while nothing moved. A person sitting at the end of a screen hears it once."
	adb logcat -d -s Nvidiator | grep "BOUNDARY:" | tail -3 | sed 's/^/  /'
	exit 1
fi
echo "Staying at the end said nothing more."

# Wrapping off: the same movement stops at the end and says the boundary instead.
echo "Turning wrapping off."
adb shell am start -W -n "$PKG/$DOOR" --es target setbool --es key navWrap --es value false >/dev/null
adb shell am force-stop "$PKG" >/dev/null
sleep 2
adb shell am start -W -n "$PKG/com.irondonkey.nvidiator.MainActivity" >/dev/null
sleep 3
reader_on || exit 1
voice_wait_for_speech 20 || exit 1
expect_main || exit 1

adb logcat -c
move_until right "End of screen" 40 || exit 1
adb logcat -c
swipe right
sleep 1
if ! adb logcat -d -s Nvidiator | grep -q "BOUNDARY: End of screen"; then
	echo "::error::with wrapping off, a forward swipe at the end did not say 'End of screen'. What the app said:"
	adb logcat -d -s Nvidiator | grep "BOUNDARY:" | tail -5 | sed 's/^/  /'
	exit 1
fi
if adb logcat -d -s Nvidiator | grep -q "BOUNDARY: Top of screen"; then
	echo "::error::with wrapping off, a forward swipe at the end wrapped to the top anyway."
	exit 1
fi
speech > /tmp/boundary-speech.txt
STILL=$(line_after "End of screen" /tmp/boundary-speech.txt)
echo "With wrapping off, after the swipe at the end the app read: ${STILL:-nothing}"
if [ -n "$LAST" ] && [ "$STILL" != "$LAST" ]; then
	echo "::error::with wrapping off the reader moved off the last item: it read '$STILL', and the last item is '$LAST'."
	exit 1
fi

# Back to the default, so the next check finds the app as a person would.
adb shell am start -W -n "$PKG/$DOOR" --es target setbool --es key navWrap --es value true >/dev/null

echo "Boundary check passed: arriving at either end says which end it is, the wrap says where it went and then reads the item, wrapping off stops at the end and stays there."
if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
	{
		echo "Boundary check"
		echo ""
		echo "- first item: $FIRST"
		echo "- last item: ${LAST:-unknown}"
		echo "- wrap on: 'Top of screen' then the first item"
		echo "- wrap off: 'End of screen' and focus stays on the last item"
	} >> "$GITHUB_STEP_SUMMARY"
fi
