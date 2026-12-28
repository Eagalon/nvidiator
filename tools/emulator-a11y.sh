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
		echo "::error::the app's accessibility service is not connected, so there is no tree to read - twice, three seconds apart. That is the app's own answer, not a slow screen."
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

# Dumps the tree and vouches for it: the window in front has to be the one the check expects.
# Everything a failure needs is printed, including what was in front instead.
a11y_expect() {
	a11y_file=$1
	a11y_want=$2
	a11y_wait=${3:-20}
	if ! a11y_dump "$a11y_file" "$a11y_wait"; then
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
