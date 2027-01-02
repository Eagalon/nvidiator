#!/bin/sh
# One way to read the screen, for every device check that reads it.
#
# The lesson from 27 December 2026, learned seven times: a check that parses an accessibility tree
# without proving which window it came from will eventually parse the wrong one and report the
# screen's contents as if they were the thing it was looking for. A stale buffer, a dialog on top,
# a screen that has not opened yet - all of them look the same to a parser, and the failure text
# then describes a screen nobody was looking at.
#
# So: dump, then ask the platform which window is in front, and refuse a tree that does not belong
# to the window the check expects. The expected window is the activity, not the title: the app's own
# Settings screen and an add-on's settings panel can share a title, and they are different
# activities.
#
# Sourced by tools/emulator-*-check.sh. Every adb call goes through the runner's shim, so a dead
# device costs a bounded wait here too.
#
# Every variable here is prefixed a11y_. These functions run in the caller's shell, so a plain name
# is a name taken from the check that sourced it: "before" in tools/emulator-voice.sh replaced the
# settings check's saved-language value on 28 December 2026, and the check then reported an app bug
# that was a variable. Nothing in a helper may set an unprefixed name.
#
#   a11y_dump FILE [SECONDS]            read the tree into FILE; non-zero if nothing came back
#   a11y_window                         the activity and window title in front, one line each
#   a11y_expect FILE ACTIVITY [SECONDS] dump, and refuse it unless ACTIVITY is the window in front
#   a11y_door                           work out which way this build's screen can be read, once
#   a11y_ui_dump FILE                   read the screen with uiautomator, in a11y_dump's shape

# The window the platform says is in front: the resumed activity, and the focused window's title.
a11y_window() {
	a11y_act=$(adb shell dumpsys activity activities 2>/dev/null | tr -d '\r' \
		| grep -m1 -E 'ResumedActivity|topResumedActivity' | sed 's/^ *//')
	a11y_win=$(adb shell dumpsys window 2>/dev/null | tr -d '\r' \
		| grep -m1 'mCurrentFocus' | sed 's/^ *//')
	echo "activity: ${a11y_act:-unknown}"
	echo "window: ${a11y_win:-unknown}"
}

# Reads the tree into $1. Returns non-zero when the app answered with nothing that is a tree, and
# says which file it left behind either way.
a11y_dump() {
	a11y_file=$1
	a11y_wait=${2:-20}
	# The log is cleared below so the tree that comes back is this dump's and not an older one. That
	# clear also takes away whatever the app said just before, which on 29 December 2026 was the one
	# thing that would have explained why the reader had gone: the service was alive and answering at
	# 01:03:44.7, the app entered core mode at 01:03:45.5, and by 01:03:46.2 there was no service to
	# ask. Keep the last few hundred lines first, so a failure can still print them.
	adb logcat -d -t 600 > /tmp/a11y-prelog.txt 2>/dev/null || true
	a11y_cleared=$(adb logcat -c 2>&1 | tr -d '\r')
	if [ -n "$a11y_cleared" ]; then
		echo "::error::the device did not clear its log ($a11y_cleared), so any tree read now would be an old one."
		return 1
	fi
	adb shell am broadcast -a com.irondonkey.nvidiator.DUMP -p "$PKG" >/dev/null 2>&1
	a11y_i=0
	while [ "$a11y_i" -lt "$a11y_wait" ]; do
		if adb logcat -d -s NvidiatorA11y | grep -q '^.*A11Y'; then
			break
		fi
		a11y_i=$((a11y_i + 1))
		sleep 1
	done
	adb logcat -d -s NvidiatorA11y | sed 's/^.*NvidiatorA11y: //' | tr -d '\r' > "$a11y_file"
	# logcat writes its own header into the buffer, so a file holding only "--------- beginning of
	# main" is a dump that produced nothing, not a screen with nothing on it.
	if [ ! -s "$a11y_file" ] || ! grep -q '^A11Y' "$a11y_file"; then
		echo "::error::the dump produced no accessibility lines, so there is nothing to read. The file is $a11y_file."
		sed 's/^/  /' "$a11y_file" 2>/dev/null | head -10
		return 1
	fi
	# The app answers a dump it could not take with a line that is not a tree. A parser that reads
	# that line as a screen with one node on it is how "the language row is not on this screen" got
	# reported for a screen nobody could see. One retry, because the connection is re-established
	# within a second or two; then the truth, with what it takes to find out why.
	if grep -q 'accessibility service is not connected' "$a11y_file"; then
		sleep 3
		adb shell am broadcast -a com.irondonkey.nvidiator.DUMP -p "$PKG" >/dev/null 2>&1
		a11y_i=0
		while [ "$a11y_i" -lt 10 ]; do
			if adb logcat -d -s NvidiatorA11y | grep -q '^.*A11Y'; then
				break
			fi
			a11y_i=$((a11y_i + 1))
			sleep 1
		done
		adb logcat -d -s NvidiatorA11y | sed 's/^.*NvidiatorA11y: //' | tr -d '\r' > "$a11y_file"
	fi
	if grep -q 'accessibility service is not connected' "$a11y_file"; then
		# The platform drops this service on this image every few runs - the setting is cleared with
		# the app's process alive, and nothing in the app has asked for it. A re-dump cannot bring it
		# back, because the platform is no longer holding it, so the harness puts back the condition
		# it set up in the first place and reads again. Said out loud, because a check that silently
		# repairs its own precondition is a check whose passes cannot be read.
		echo "::warning::the reader was gone (the platform dropped the service, which this image does every few runs). Putting it back the way this check set it up, and reading again."
		# Every restore leaves a record of what the app did about the reader leaving, because a
		# harness that repairs its own precondition must not also erase the evidence. The guard's own
		# line says which way it noticed: the spoken notice, the felt pattern, a quiet decision
		# because the last screen was the system Settings, or nothing at all - and nothing at all is
		# a finding about the guard, not about the emulator.
		# tr first: logcat's lines end in CR LF, and a character class written to exclude a carriage
		# return excludes the letters backslash and r instead, which cut the line at the first "r".
		a11y_guard_line=$( { cat /tmp/a11y-prelog.txt 2>/dev/null; adb logcat -d 2>/dev/null; } \
			| tr -d '\r' | grep -o 'READER-GONE: .*' | head -1 || true)
		case "$a11y_guard_line" in
			*"notifications are not permitted"*) a11y_guard_kind="the spoken sentence, with the notification refused" ;;
			*"spoke the notice"*) a11y_guard_kind="the spoken notice" ;;
			*"felt the pattern"*) a11y_guard_kind="the felt pattern" ;;
			*"quiet"*) a11y_guard_kind="a quiet decision (the last screen was the system Settings)" ;;
			*) a11y_guard_kind="nothing" ;;
		esac
		echo "  the app's guard said: ${a11y_guard_line:-no READER-GONE line at all} ($a11y_guard_kind)"
		{
			echo "$a11y_pkg $(date -u +%H:%M:%S) $a11y_guard_kind"
		} >> /tmp/a11y-restores.log 2>/dev/null || true
		a11y_pkg=$(adb shell pm list packages 2>/dev/null | tr -d '\r' | sed -n 's/^package:\(com\.irondonkey\.[a-z.]*\)$/\1/p' | head -1)
		if [ -n "$a11y_pkg" ]; then
			adb shell settings put secure enabled_accessibility_services \
				"$a11y_pkg/com.irondonkey.nvidiator.NvidiatorService" >/dev/null 2>&1 || true
			adb shell settings put secure accessibility_enabled 1 >/dev/null 2>&1 || true
			# The setting is the platform's instruction; the service has to be bound again before
			# there is a tree to read, and that takes a few seconds on a loaded emulator.
			a11y_i=0
			while [ "$a11y_i" -lt 20 ]; do
				if adb shell dumpsys accessibility 2>/dev/null | grep -i 'bound services' | grep -qi nvidiator; then
					break
				fi
				a11y_i=$((a11y_i + 1))
				sleep 1
			done
			sleep 2
			adb shell am broadcast -a com.irondonkey.nvidiator.DUMP -p "$PKG" >/dev/null 2>&1
			a11y_i=0
			while [ "$a11y_i" -lt 10 ]; do
				if adb logcat -d -s NvidiatorA11y | grep -q '^.*A11Y'; then
					break
				fi
				a11y_i=$((a11y_i + 1))
				sleep 1
			done
			adb logcat -d -s NvidiatorA11y | sed 's/^.*NvidiatorA11y: //' | tr -d '\r' > "$a11y_file"
		fi
	fi
	# The service can be bound again and still answer "not connected" for a while: after a core-mode
	# restart the app destroys the old service and the new one has to come up before its bridge can
	# read anything. On 2 January 2027 the settings check gave up at that point and the very next
	# dump, seconds later, read 18 nodes (run 53267161371). So the app's own answer is asked again,
	# patiently, before it is taken as the answer.
	if grep -q 'accessibility service is not connected' "$a11y_file"; then
		a11y_i=0
		while [ "$a11y_i" -lt 12 ] && grep -q 'accessibility service is not connected' "$a11y_file"; do
			sleep 5
			adb shell am broadcast -a com.irondonkey.nvidiator.DUMP -p "$PKG" >/dev/null 2>&1
			sleep 2
			adb logcat -d -s NvidiatorA11y | sed 's/^.*NvidiatorA11y: //' | tr -d '\r' > "$a11y_file"
			a11y_i=$((a11y_i + 1))
		done
		if ! grep -q 'accessibility service is not connected' "$a11y_file"; then
			echo "The reader came back after the wait, so the tree was read: $(grep -c '^A11Y' "$a11y_file") lines."
		fi
	fi
	if grep -q 'accessibility service is not connected' "$a11y_file"; then
		echo "::error::the app's accessibility service is not connected, so there is no tree to read - twice, three seconds apart, again after the harness put the service back, and through a further 60 seconds of asking. That is the app's own answer, not a slow screen."
		echo "  the app's process: $(adb shell pidof "$PKG" 2>/dev/null | tr -d '\r')"
		echo "  the service the platform is asked for: $(adb shell settings get secure enabled_accessibility_services 2>/dev/null | tr -d '\r')"
		echo "  what the platform says about the service itself:"
		adb shell dumpsys accessibility 2>/dev/null | grep -iE "nvidiator|bound services|enabled services|disabled" | head -8 | sed 's/^/    /'
		# A service the platform turned off for crashing says so in the platform's own words, which
		# is a different cause from one the app turned off itself.
		adb logcat -d 2>/dev/null | grep -iE "disabling service|accessibility.*(crash|unresponsive)|crash.*accessibility" | tail -6 | sed 's/^/    /'
		# And the platform's own account, by tag rather than by phrase: the wording changes between
		# Android versions, and this is the one place that says whether the platform let the
		# service go or the app did.
		echo "  the platform's accessibility log:"
		adb logcat -d -s AccessibilityManagerService 2>/dev/null | tail -12 | sed 's/^/    /'

		# And what the app said just before this dump, which the dump's own log clear took away: the
		# line that says why the service went is usually written a second or two earlier.
		if [ -s /tmp/a11y-prelog.txt ]; then
			echo "  the app's own lines from just before this dump, kept before the log was cleared:"
			grep -E ' (W|E|I) (Nvidiator|NvidiatorService|NvidiatorA11y|NvidiatorCrash|AndroidRuntime)' /tmp/a11y-prelog.txt \
				| tail -20 | sed 's/^/    /'
		fi

		# The app's own lines, by process id: filtering the whole log by word matches Google Play
		# services and the platform talking about unrelated things, which is how a stack in the
		# app's speech path got buried under DeadObjectException noise.
		app_pid=$(adb shell pidof "$PKG" 2>/dev/null | tr -d '\r' | awk '{print $1}')
		echo "  the app's own last words, by process ${app_pid:-unknown}, including anything it threw:"
		if [ -n "$app_pid" ]; then
			adb logcat -d --pid="$app_pid" 2>/dev/null | tail -40 | sed 's/^/    /'
		else
			adb logcat -d 2>/dev/null | grep -E " (W|E|I) (Nvidiator|NvidiatorService|NvidiatorA11y|NvidiatorCrash|AndroidRuntime)" | tail -40 | sed 's/^/    /'
		fi
		return 1
	fi
	return 0
}

# Which way this build's screen can be read. The app answers a debug dump only in a debug build:
# a published build is a release build and carries no debug door, so the app cannot be asked for
# its own tree at all. uiautomator reads any app's screen from outside, which is also the view a
# person's route has, so it is the fallback rather than a reason to stop.
a11y_door() {
	[ -n "${a11y_door_way:-}" ] && return 0
	adb logcat -c >/dev/null 2>&1 || true
	adb shell am broadcast -a com.irondonkey.nvidiator.DUMP -p "$PKG" >/dev/null 2>&1 || true
	a11y_door_i=0
	a11y_door_no_reader=0
	while [ "$a11y_door_i" -lt 5 ]; do
		# A tree, not just any A11Y line: the app answers a dump it could not take with "the app's
		# accessibility service is not connected", which also begins A11Y. Counting that as an
		# answer made the door say the app had answered while the reader was already gone, and it
		# hid the moment a reader disappeared on 29 December 2026.
		if adb logcat -d -s NvidiatorA11y 2>/dev/null | grep -qE 'A11Y: [0-9]+ nodes|A11Y node '; then
			a11y_door_way=app
			echo "The app answered its own debug dump, so its tree is what this check reads."
			return 0
		fi
		if adb logcat -d -s NvidiatorA11y 2>/dev/null | grep -q 'accessibility service is not connected'; then
			a11y_door_no_reader=1
			break
		fi
		a11y_door_i=$((a11y_door_i + 1))
		sleep 1
	done
	if [ "$a11y_door_no_reader" -eq 1 ]; then
		# The build has the door and the reader is off. That is a different fault from a build
		# with no door, and it is the one a dump should report rather than route around.
		a11y_door_way=app
		echo "The app has the debug door and answered that its accessibility service is not connected: the reader is off, which the dump below will say in the app's own words."
		return 0
	fi
	a11y_door_way=uiautomator
	echo "This build answers no debug dump, as a release build does not. Reading the screen with uiautomator, which is the view a person's route has."
	return 0
}

# Reads the screen into $1 in the same shape a11y_dump writes, so a check that parses one parses
# the other: "A11Y node N dDEPTH CLASS text=... desc=... checked=... at=X,Y".
a11y_ui_dump() {
	a11y_ui_file=$1
	a11y_ui_i=0
	while [ "$a11y_ui_i" -lt 3 ]; do
		if adb shell uiautomator dump /sdcard/a11y-ui.xml >/dev/null 2>&1 \
			&& adb shell cat /sdcard/a11y-ui.xml > /tmp/a11y-ui-raw.xml 2>/dev/null \
			&& python3 - /tmp/a11y-ui-raw.xml > "$a11y_ui_file" <<'A11YUI'
import re, sys
try:
    doc = open(sys.argv[1], encoding="utf-8", errors="replace").read()
except OSError:
    sys.exit(1)
if "<node" not in doc:
    sys.exit(1)
depth = 0
num = 0
out = []
for m in re.finditer(r"<node\b[^>]*?(/?)>|</node>", doc):
    tok = m.group(0)
    if tok.startswith("</"):
        depth = max(0, depth - 1)
        continue
    self_closed = m.group(1) == "/"
    def attr(name):
        a = re.search(name + r'="([^"]*)"', tok)
        return a.group(1) if a else ""
    cls = attr("class").rsplit(".", 1)[-1]
    b = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', tok)
    if b:
        x1, y1, x2, y2 = map(int, b.groups())
        at = "%d,%d" % ((x1 + x2) // 2, (y1 + y2) // 2)
    else:
        at = "?"
    num += 1
    out.append('A11Y node %d d%d %s text="%s" desc="%s" checked=%s at=%s'
               % (num, depth, cls, attr("text"), attr("content-desc"), attr("checked") or "-", at))
    if not self_closed:
        depth += 1
print("\n".join(out))
A11YUI
		then
			return 0
		fi
		a11y_ui_i=$((a11y_ui_i + 1))
		sleep 2
	done
	echo "::error::uiautomator produced no tree after three tries, so there is nothing to read."
	return 1
}

# Dumps the tree and vouches for it: the window in front has to be the one the check expects.
# Everything a failure needs is printed, including what was in front instead.
a11y_expect() {
	a11y_file=$1
	a11y_want=$2
	a11y_wait=${3:-20}
	a11y_door
	if [ "$a11y_door_way" = "uiautomator" ]; then
		if ! a11y_ui_dump "$a11y_file"; then
			echo "  what was in front when it was asked:"
			a11y_window | sed 's/^/    /'
			return 1
		fi
	elif ! a11y_dump "$a11y_file" "$a11y_wait"; then
		echo "  what was in front when it was asked:"
		a11y_window | sed 's/^/    /'
		return 1
	fi
	a11y_act=$(a11y_window | sed -n 's/^activity: //p')
	if ! echo "$a11y_act" | grep -q "$a11y_want"; then
		echo "::error::the tree is from the wrong window: the check expected $a11y_want and the screen in front was ${a11y_act:-unknown}."
		echo "  the window:"
		a11y_window | sed 's/^/    /'
		echo "  the tree it read, $a11y_file:"
		sed 's/^/    /' "$a11y_file" | head -20
		return 1
	fi
	return 0
}
