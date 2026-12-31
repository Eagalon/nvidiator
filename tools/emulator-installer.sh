#!/bin/sh
# One way to drive Android's package installer, for every device check that has to get a file into
# it.
#
# Why this exists: until 30 December 2026 no check had ever gone past handing a file to the
# installer. The update check stopped at "downloaded", the patch check stopped at "the file is the
# published APK, byte for byte", and a real phone then said "There was a problem parsing the package"
# about a file that was exactly right. Everything about the file was proved and nothing about the
# handoff, because the handoff is the part that needs a screen driven.
#
# The installer is not our app, so its screen is read with uiautomator and its controls are found by
# their labels. It also stages the file before it offers a button - InstallStaging is the screen while
# it reads and verifies what it was handed - so the button is waited for rather than expected.
#
# Sourced by tools/emulator-*-check.sh. Every variable here is prefixed inst_: these functions run in
# the caller's shell, and a plain name is a name taken from the check that sourced it.
#
#   inst_dump                      read the screen in front into /tmp/installer-ui.xml
#   inst_screen_text               the labels on it, one per line
#   inst_refused                   true when it says it will not take the file
#   inst_tap LABEL...              tap the first control with one of those labels, if it is there
#   inst_wait_for_installer SECS   wait until the installer's window is in front
#   inst_shade_tap LABEL...        open the notification shade, tap that action, close it again

inst_dump() {
	adb shell uiautomator dump /sdcard/installer-ui.xml >/dev/null 2>&1 || true
	adb shell cat /sdcard/installer-ui.xml > /tmp/installer-ui.xml 2>/dev/null || true
}

inst_screen_text() {
	sed -n 's/.*text="\([^"]*\)".*/  \1/p' /tmp/installer-ui.xml | grep -v '^  $' | head -12
}

# The installer's wording varies by version and vendor, so the shapes are matched rather than one
# sentence.
inst_refused() {
	grep -qiE 'problem parsing|could not be parsed|not a valid package|invalid package|cannot be installed' /tmp/installer-ui.xml
}

# Taps the first control on the dumped screen whose text or description is one of the labels, the
# ones named first preferred.
inst_tap() {
	inst_xy=$(python3 - "$@" <<'INSPY'
import re, sys
wants = [w.lower() for w in sys.argv[1:]]
try:
	text = open("/tmp/installer-ui.xml", encoding="utf-8", errors="replace").read()
except OSError:
	sys.exit(0)
best = None
for node in re.finditer(r'<node[^>]*>', text):
	tag = node.group(0)
	label = ""
	for attr in ("text", "content-desc"):
		m = re.search(attr + r'="([^"]*)"', tag)
		if m and m.group(1).strip():
			label = m.group(1).strip()
			break
	if not label or label.lower() not in wants:
		continue
	m = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', tag)
	if not m:
		continue
	x1, y1, x2, y2 = (int(v) for v in m.groups())
	rank = wants.index(label.lower())
	if best is None or rank < best[0]:
		best = (rank, (x1 + x2) // 2, (y1 + y2) // 2, label)
if best:
	print("%d %d %s" % (best[1], best[2], best[3]))
INSPY
)
	if [ -z "$inst_xy" ]; then
		return 1
	fi
	# The label is the rest of the line after the two coordinates: a label with spaces in it
	# ("Download and install") is not one word, and printing only the first read as a different
	# control being tapped.
	inst_label=$(echo "$inst_xy" | cut -d' ' -f3-)
	inst_x=$(echo "$inst_xy" | cut -d' ' -f1)
	inst_y=$(echo "$inst_xy" | cut -d' ' -f2)
	echo "Tapping '$inst_label' at $inst_x,$inst_y on the screen in front."
	adb shell input tap "$inst_x" "$inst_y"
	sleep 3
	return 0
}

# Waits for the installer's window. Prints the window it found, and says what was in front if it
# never came, so a check that fails here says whether the handoff happened at all.
inst_wait_for_installer() {   # $1 = seconds
	inst_i=0
	while [ "$inst_i" -lt "$1" ]; do
		inst_front=$(a11y_window)
		if echo "$inst_front" | grep -qi 'packageinstaller\|PackageInstaller'; then
			echo "Android's installer is in front, as it is after the app hands the file over."
			return 0
		fi
		inst_i=$((inst_i + 1))
		sleep 1
	done
	echo "::error::Android's installer never opened, so the app's handoff did not happen at all. What was in front:"
	a11y_window | sed 's/^/  /'
	return 1
}

# The notification's Install action: a build that downloads in the background hands the file over
# from there, and a person opens the shade and taps it.
inst_shade_tap() {   # $1.. = labels
	# The notification has to exist before the shade can hold it: the download finishes and posts a
	# moment later, and opening the shade a second early is a check failing on its own timing.
	inst_i=0
	while [ "$inst_i" -lt 30 ]; do
		if adb shell dumpsys notification --noredact 2>/dev/null | grep -qi 'irondonkey'; then
			break
		fi
		inst_i=$((inst_i + 1))
		sleep 1
	done
	echo "Opening the notification shade for the install action."
	# Two ways, because the command is not honoured on every image: a swipe down from the top edge is
	# what a person does, and the status bar command is the fallback. Neither is assumed to have
	# worked - the window in front is what decides, and nothing is tapped until it says the shade.
	adb shell input swipe 160 0 160 700 250 >/dev/null 2>&1 || true
	sleep 2
	if ! a11y_window | grep -qi 'NotificationShade\|StatusBar'; then
		adb shell cmd statusbar expand-notifications >/dev/null 2>&1 || true
		sleep 2
	fi
	inst_i=0
	while [ "$inst_i" -lt 12 ]; do
		if a11y_window | grep -qi 'NotificationShade\|StatusBar'; then
			break
		fi
		inst_i=$((inst_i + 1))
		sleep 1
	done
	echo "  in front: $(a11y_window | tr '\n' ' ')"
	if ! a11y_window | grep -qi 'NotificationShade\|StatusBar'; then
		echo "::warning::the notification shade would not open on this image, so the notification's install action could not be driven. Nothing below this line is a result about it."
		return 1
	fi
	# The action can sit behind the notification's own expander, so the row is pulled open between
	# attempts rather than the shade being declared empty on the first look.
	inst_i=0
	while [ "$inst_i" -lt 6 ]; do
		inst_dump
		if inst_tap "$@"; then
			sleep 3
			return 0
		fi
		adb shell input swipe 160 520 160 300 200 >/dev/null 2>&1 || true
		sleep 2
		inst_i=$((inst_i + 1))
	done
	echo "The shade had no such action. What it held:"
	inst_screen_text || true
	head -c 1500 /tmp/installer-ui.xml | sed 's/^/  /' || true
	adb shell cmd statusbar collapse >/dev/null 2>&1 || true
	return 1
}
