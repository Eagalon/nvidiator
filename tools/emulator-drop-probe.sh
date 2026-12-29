#!/bin/sh
# Forces the reader drop instead of waiting for a pipeline run to catch it.
#
# The settings check loses the app's accessibility service now and then, seconds after it connects,
# with the platform clearing enabled_accessibility_services while the app's process stays alive. It
# happens often enough to spoil a run and too rarely to study one run at a time, so this probe does
# one thing: enable, watch, repeat - and when the service goes, print what the platform says about
# why, before anything else is touched.
#
#   sh tools/emulator-drop-probe.sh setting      12 trials, enabled by writing the secure setting
#   sh tools/emulator-drop-probe.sh ui           12 trials, enabled the way a person does
#   sh tools/emulator-drop-probe.sh setting,ui    both, in that order
#   sh tools/emulator-drop-probe.sh setting 20 10   twenty trials, ten seconds of watching each
#
# Two more modes exist to test one thing: whether asking the app for its own accessibility tree is
# what takes the service away. In both the reader is enabled the way the checks enable it and left
# alone; the only difference is that `dump` sends the app's DUMP broadcast once a second while it
# watches and `quiet` sends nothing.
#
#   sh tools/emulator-drop-probe.sh dump,quiet 3 20   the clean experiment, both arms
#
# And the same two arms with a freshly restarted process behind each enable, which is what a check
# does before it runs and what a person's first enable after a reboot looks like:
#
#   sh tools/emulator-drop-probe.sh fresh,freshdump 6 20
#
# The first number is trials per mode, the second is how long each trial watches before it counts
# as a service that stayed. A drop is found within a second of happening.
set -e

. "$(dirname "$0")/emulator-a11y.sh"
. "$(dirname "$0")/emulator-voice.sh"

adb wait-for-device
PKG=com.irondonkey.nvidiator.sidebyside
SELF="$PKG/com.irondonkey.nvidiator.NvidiatorService"

MODES=${1:-setting}
TRIALS=${2:-12}
HOLD=${3:-8}
BUILD=${4:-debug}

DROPS=0
TRIALS_DONE=0
FIRST_DROP_AT=""

# The probe runs instead of the checks, so nothing has installed the app: the install check is what
# normally does that. It installs the variant it is asked for and starts it once, because a freshly
# installed app does not bind its service until it has been through its own start.
install_app() {
	case "$BUILD" in
	release)
		# The debug-signed copy is named ...-DEBUG-SIGNED-not-a-release.apk, and a glob is case
		# sensitive, so "not debug" has to be said case-insensitively or it picks the debug build
		# and calls it release.
		APK=$(find apks -type f -name '*x86_64*.apk' ! -iname '*debug*' | head -1)
		;;
	*) APK=$(find apks -type f -name '*x86_64*debug*.apk' | head -1) ;;
	esac
	if [ -z "$APK" ]; then
		echo "::error::no $BUILD x86_64 APK in apks/, so there is nothing to probe. What is there:"
		find apks -type f -name '*.apk' 2>/dev/null | sort | sed 's/^/  /'
		return 1
	fi
	echo "Installing $APK (the $BUILD build)."
	adb uninstall "$PKG" >/dev/null 2>&1 || true
	adb install -r "$APK" >/dev/null 2>&1 || { echo "::error::the APK would not install: $APK"; return 1; }
	adb shell pm list packages | grep -q "$PKG" || { echo "::error::the app is not installed after installing $APK"; return 1; }
	echo "Installed versionName: $(adb shell dumpsys package "$PKG" | grep -m1 versionName | sed 's/.*versionName=//' | tr -d '\r')"
	adb shell am start -W -n "$PKG/com.irondonkey.nvidiator.MainActivity" >/dev/null 2>&1 || true
	sleep 5
}

bound_now() {
	adb shell dumpsys accessibility 2>/dev/null | grep -i 'bound services' | grep -qi nvidiator
}

setting_on() {
	adb shell settings put secure enabled_accessibility_services "$SELF" >/dev/null 2>&1 || true
	adb shell settings put secure accessibility_enabled 1 >/dev/null 2>&1 || true
}

# Deleting the row is what turns it off; writing an empty value through adb shell passes no
# argument at all, and the first probe died on exactly that.
setting_off() {
	adb shell settings delete secure enabled_accessibility_services >/dev/null 2>&1 || true
	adb shell settings put secure accessibility_enabled 0 >/dev/null 2>&1 || true
}

# The row on the Accessibility page, then the switch on the app's own page. A person's route ends
# with the platform writing the setting itself, which is the difference this mode exists to test.
# The system Settings screens cannot be read through the app: the tree the checks read is the app's
# own accessibility service, and on this route it is off by design. uiautomator does not need a
# reader, so the person's route is driven from that instead.
ui_nodes() {   # prints "class<TAB>label<TAB>x<TAB>y" for every labelled node on screen
	adb shell uiautomator dump /sdcard/probe-ui.xml >/dev/null 2>&1 || return 1
	adb shell cat /sdcard/probe-ui.xml > /tmp/probe-ui.xml 2>/dev/null || return 1
	python3 - /tmp/probe-ui.xml <<'UIX'
import re, sys
try:
    doc = open(sys.argv[1], encoding="utf-8", errors="replace").read()
except OSError:
    sys.exit(1)
for m in re.finditer(r"<node[^>]*>", doc):
    n = m.group(0)
    b = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', n)
    if not b:
        continue
    cls = (re.search(r'class="([^"]*)"', n) or [None, ""])[1]
    text = (re.search(r'text="([^"]*)"', n) or [None, ""])[1]
    desc = (re.search(r'content-desc="([^"]*)"', n) or [None, ""])[1]
    label = (text or desc).strip()
    x1, y1, x2, y2 = map(int, b.groups())
    print("%s\t%s\t%d\t%d" % (cls.rsplit(".", 1)[-1], label, (x1 + x2) // 2, (y1 + y2) // 2))
UIX
}

ui_on() {
	adb shell am start -a android.settings.ACCESSIBILITY_SETTINGS >/dev/null 2>&1
	sleep 3
	ui_nodes > /tmp/probe-ui.txt || { echo "  uiautomator could not dump the Accessibility page."; return 1; }
	row=$(awk -F'\t' 'tolower($2) ~ /nvidiator/ {print $3" "$4; exit}' /tmp/probe-ui.txt)
	if [ -z "$row" ]; then
		echo "  the Accessibility page shows no Nvidiator row; what it shows:"
		head -25 /tmp/probe-ui.txt | sed 's/^/    /'
		return 1
	fi
	adb shell input tap $row
	sleep 3
	ui_nodes > /tmp/probe-ui2.txt || { echo "  uiautomator could not dump the app's accessibility page."; return 1; }
	toggle=$(awk -F'\t' '$1 == "Switch" {print $3" "$4; exit}' /tmp/probe-ui2.txt)
	if [ -z "$toggle" ]; then
		toggle=$(awk -F'\t' 'tolower($2) ~ /^(off|use nvidiator)/ {print $3" "$4; exit}' /tmp/probe-ui2.txt)
	fi
	if [ -z "$toggle" ]; then
		echo "  the app's accessibility page has no switch the probe can find; what it shows:"
		head -25 /tmp/probe-ui2.txt | sed 's/^/    /'
		return 1
	fi
	adb shell input tap $toggle
	sleep 2
	adb shell input keyevent 4 >/dev/null 2>&1 || true
	adb shell input keyevent 4 >/dev/null 2>&1 || true
	return 0
}

# The checks that lost the service were both holding a screen of the app's own when they enabled it:
# the settings check its Settings screen, the add-on check the wx panel. This mode does the same, so
# "enabled and idle" and "enabled with a screen open" are different trials rather than one guess.
screen_on() {
	adb shell am start -W -n "$PKG/com.irondonkey.nvidiator.DebugTrampoline" --es target settings >/dev/null 2>&1 || true
	sleep 3
}

# What the runner does to the app before every check (reset_language in emulator-run-checks.sh): stop
# it, write a preference through the debug door, stop it again. The check then enables the reader in a
# process that has just been restarted, which is the one thing the probe's other arms never do.
fresh_process() {
	adb shell am force-stop "$PKG" >/dev/null 2>&1 || true
	adb shell am start -W -n "$PKG/com.irondonkey.nvidiator.DebugTrampoline" --es target setpref \
		--es key language --es value en >/dev/null 2>&1 || true
	sleep 1
	adb shell am force-stop "$PKG" >/dev/null 2>&1 || true
}

ui_off() {
	ui_on || return 1
	sleep 1
	ui_on || return 1
	return 0
}

# What the platform said about the service, in its own words, and what the app said around it.
capture() {   # $1 = mode, $2 = seconds it lasted
	echo "::warning::THE SERVICE WENT, mode $1, ${2}s after it connected."
	echo "  the platform's accessibility log:"
	adb logcat -d -s AccessibilityManagerService 2>/dev/null | tail -25 | sed 's/^/    /'
	echo "  what the platform says about the service now:"
	adb shell dumpsys accessibility 2>/dev/null | grep -iE "nvidiator|bound services|enabled services" | head -6 | sed 's/^/    /'
	echo "  the setting: $(adb shell settings get secure enabled_accessibility_services 2>/dev/null | tr -d '\r')"
	app_pid=$(adb shell pidof "$PKG" 2>/dev/null | tr -d '\r' | awk '{print $1}')
	echo "  the app's process: ${app_pid:-none}"
	if [ -n "$app_pid" ]; then
		echo "  the app's own last words:"
		adb logcat -d --pid="$app_pid" 2>/dev/null | grep -vE "CCodec|BufferPool|EGL_emulation|Codec2Client|hw-BpHwBinder|MediaCodec" | tail -25 | sed 's/^/    /'
	fi
}

install_app || exit 1

for mode in $(echo "$MODES" | tr ',' ' '); do
	echo "=== drop probe: $mode, $TRIALS trials, watching ${HOLD}s each ==="
	# Counted per mode as well as overall: with more than one mode in a run, a running total
	# makes the second mode's line read as if it had done the first mode's trials too.
	MODE_DROPS=0
	MODE_TRIALS=0
	i=0
	while [ "$i" -lt "$TRIALS" ]; do
		adb logcat -c >/dev/null 2>&1 || true
		case "$mode" in
		ui)
			ui_on || { echo "::error::the probe could not enable the service by a person's route, so this mode has no result."; exit 1; }
			;;
		dump|quiet)
			ensure_voice
			setting_off
			sleep 2
			setting_on
			;;
		fresh|freshdump)
			fresh_process
			ensure_voice
			setting_off
			sleep 1
			setting_on
			;;
		screen)
			setting_off
			sleep 2
			screen_on
			setting_on
			;;
		*)
			setting_off
			sleep 2
			setting_on
			;;
		esac
		# It takes a moment to bind; a service that never binds at all is not a drop, it is a
		# failed enable, and it is counted separately rather than blamed on the app.
		bound=0
		k=0
		while [ "$k" -lt 5 ]; do
			if bound_now; then bound=1; break; fi
			k=$((k + 1))
			sleep 1
		done
		if [ "$bound" -eq 0 ]; then
			echo "  trial $((i + 1)): the service never bound, so this enable is not a trial."
			i=$((i + 1))
			continue
		fi
		TRIALS_DONE=$((TRIALS_DONE + 1))
		MODE_TRIALS=$((MODE_TRIALS + 1))
		# The checks wait for speech before they read a tree, and so does this: the two arms have to
		# differ in the broadcast and in nothing else.
		case "$mode" in dump|quiet|fresh|freshdump)
			voice_wait_for_speech 30 >/dev/null 2>&1 || echo "  trial $((i + 1)): the app never said SPEECH-READY; watching anyway, which is the same for both arms."
		esac
		survived=0
		k=0
		while [ "$k" -lt "$HOLD" ]; do
			k=$((k + 1))
			if [ "$mode" = "dump" ] || [ "$mode" = "freshdump" ]; then
				adb shell am broadcast -a com.irondonkey.nvidiator.DUMP -p "$PKG" >/dev/null 2>&1 || true
			fi
			sleep 1
			if ! bound_now; then
				survived=$k
				break
			fi
		done
		if [ "$survived" -ne 0 ]; then
			DROPS=$((DROPS + 1))
			MODE_DROPS=$((MODE_DROPS + 1))
			[ -z "$FIRST_DROP_AT" ] && FIRST_DROP_AT="$survived"
			capture "$mode" "$survived"
		else
			echo "  trial $((i + 1)): still bound after ${HOLD}s."
		fi
		if [ "$mode" = "setting" ]; then
			setting_off
		fi
		i=$((i + 1))
	done
	echo "=== $mode: $MODE_DROPS drops in $MODE_TRIALS enables"
done

echo "Drop probe: $DROPS drops in $TRIALS_DONE enables. First drop after ${FIRST_DROP_AT:-no} seconds."
if [ "$DROPS" -gt 0 ]; then
	RATE=$(awk "BEGIN{printf \"%.0f\", 100*$DROPS/$TRIALS_DONE}")
	echo "That is $RATE drops per hundred enables."
fi
