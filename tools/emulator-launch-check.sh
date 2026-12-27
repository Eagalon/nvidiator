#!/bin/sh
# Proves that a launch check which could not run does not record that it did.
#
# The finding: MainActivity stamped LAST_CHECK before the check ran. The stamp is what keeps the
# next six hours quiet, so a check that never happened silenced the six hours after it - the person
# saw nothing, and nothing told them why. The fix records the stamp only when the check really
# looked (the same rule UpdateActivity already kept).
#
# The case used here is the core not being up, which is the state the guard exists for and the one
# the log names: a check that could not look. The check reads the saved stamp, not the screen.
set -e

adb wait-for-device
PKG=com.irondonkey.nvidiator.sidebyside
DOOR=com.irondonkey.nvidiator.DebugTrampoline
STAMP=updateLastCheck
TRY=updateLastTry
SERVICE=com.irondonkey.nvidiator.NvidiatorService
SELF="$PKG/$SERVICE"

prefs_file() {
	for f in "shared_prefs/nvidiator.xml" "/data/user_de/0/$PKG/shared_prefs/nvidiator.xml"; do
		if adb shell run-as "$PKG" cat "$f" 2>/dev/null | tr -d '\r' | grep -q "<string name=\"$1\">"; then
			echo "$f"
			return 0
		fi
	done
	return 1
}

read_pref() {
	f=$(prefs_file "$1") || return 1
	adb shell run-as "$PKG" cat "$f" 2>/dev/null | tr -d '\r' \
		| sed -n "s#.*<string name=\"$1\">\([^<]*\)</string>.*#\1#p"
}

echo "Clearing the launch-check stamp and opening the app with no core."
adb shell am force-stop "$PKG"
adb shell am start -W -n "$PKG/$DOOR" --es target setpref --es key "$STAMP" --es value 0 >/dev/null
adb shell am start -W -n "$PKG/$DOOR" --es target setpref --es key "$TRY" --es value 0 >/dev/null
before=$(read_pref "$STAMP")
if [ "$before" != "0" ]; then
	echo "::error::could not clear $STAMP: read '$before'. Nothing below would mean anything."
	exit 1
fi
echo "The stamp is cleared: $STAMP=$before"

# The check now lives in the accessibility service, which is the process that is alive when the app
# is closed, so the reader has to be on for the check to run at all. It is turned off again at the
# end, the way every other check leaves the device.
reader_before=$(adb shell settings get secure enabled_accessibility_services 2>/dev/null | tr -d '\r')
restore_reader() {
	if [ -n "$reader_before" ] && [ "$reader_before" != "null" ]; then
		adb shell settings put secure enabled_accessibility_services "$reader_before" >/dev/null 2>&1
	else
		adb shell settings delete secure enabled_accessibility_services >/dev/null 2>&1
		adb shell settings put secure accessibility_enabled 0 >/dev/null 2>&1
	fi
}
trap restore_reader EXIT
adb shell settings put secure enabled_accessibility_services "$SELF" >/dev/null 2>&1
adb shell settings put secure accessibility_enabled 1 >/dev/null 2>&1

adb logcat -c
adb shell am start -W -n "$PKG/$DOOR" --es target main --ez noCore true >/dev/null

i=0
while [ "$i" -lt 60 ]; do
	if adb logcat -d -s NvidiatorLaunch | grep -qE "(LAUNCH|SERVICE)-CHECK: asked"; then
		break
	fi
	i=$((i + 1))
	sleep 1
done
asked=$(adb logcat -d -s NvidiatorLaunch | grep -E "(LAUNCH|SERVICE)-CHECK: asked" | tail -1)
if [ -z "$asked" ]; then
	echo "::error::the app never asked for a launch check, so nothing was tested. What it logged:"
	adb logcat -d -s NvidiatorLaunch NvidiatorTrampoline | tail -20 | sed 's/^/  /'
	exit 1
fi
echo "The app asked: $asked"

case "$asked" in
	*state=notReady*) echo "The check could not run, which is the case this check needs." ;;
	*)
		echo "::error::the launch check did not end up in the state this check is about (it needed notReady)."
		exit 1
		;;
esac

# A moment for the preference file, then read it from outside the app.
sleep 3
adb shell am force-stop "$PKG"
after=$(read_pref "$STAMP")
echo "The stamp after a check that could not run: $STAMP=$after"

if [ "$after" != "$before" ]; then
	echo "::error::a launch check that could not run recorded that it did: $STAMP went from '$before' to '$after'."
	echo "  The next six hours would be silent for no reason."
	exit 1
fi

echo "Launch-check check passed: a check that could not run left the stamp alone."
