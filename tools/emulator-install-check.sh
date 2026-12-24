#!/bin/sh
# Installs the built APK on a running emulator and files one real report through the app, then
# prints the ticket reference the app got back.
#
# This is the CI proof that the app installs and that a report reaches the tracker from inside an
# installed build, rather than from a test that only exercises the client module. It runs inside
# reactivecircus/android-emulator-runner, which starts the emulator and then runs this file; the
# action runs a multi-line script one line at a time, so the steps live here instead.
#
# The report is a real one: it leaves a ticket in the project's group, and says it came from the
# emulator. The screen is driven by an intent that only a debug build honours.
set -e

adb wait-for-device

i=0
while [ "$i" -lt 60 ]; do
	if [ "$(adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" = "1" ]; then
		break
	fi
	i=$((i + 1))
	sleep 5
done
echo "Emulator booted after $((i * 5)) seconds of waiting."

echo "The downloaded artifact holds:"
find apks -type f | sort

# The APK for this emulator: its own ABI, else the universal build, else whatever is there.
APK=$(find apks -type f -name '*x86_64*.apk' | head -1)
[ -n "$APK" ] || APK=$(find apks -type f -name '*universal*.apk' | head -1)
[ -n "$APK" ] || APK=$(find apks -type f -name '*.apk' | head -1)
if [ -z "$APK" ]; then
	echo "::error::no APK in the downloaded artifact"
	exit 1
fi
echo "Installing $APK"
adb install -r "$APK"

adb shell pm list packages | grep -q com.irondonkey.nvidiator.sidebyside || {
	echo "::error::the app is not installed"
	exit 1
}
echo "Installed: the package manager lists com.irondonkey.nvidiator.sidebyside."

# The trampoline, not ReportActivity: that one is unexported on purpose, and only debug builds
# carry a startable door (src/debug/AndroidManifest.xml). No target extra means the report screen.
# Filing a report leaves a ticket in the project's group, so an ordinary run does not file one:
# it opens the screen and checks that it is there. Only a release run, dispatched with
# file_report ticked, files.
if [ "${FILE_REPORT:-false}" = "true" ]; then
	AUTOSEND=true
else
	AUTOSEND=false
fi

adb shell am start -W -n \
	com.irondonkey.nvidiator.sidebyside/com.irondonkey.nvidiator.DebugTrampoline \
	--es kind bug \
	--es subject "Emulator install check" \
	--es body "Filed by the CI emulator from an installed debug build, to prove the path from the app to the tracker." \
	--ez autosend "$AUTOSEND"

if [ "$AUTOSEND" = "false" ]; then
	# The screen has to be the one in front, or the app did not open it at all.
	adb shell dumpsys activity activities | grep -m1 'ResumedActivity' || true
	if ! adb shell dumpsys activity activities | grep -q 'com.irondonkey.nvidiator.ReportActivity'; then
		echo "::error::the report screen did not open in the installed app"
		exit 1
	fi
	echo "Installed, and the report screen opened; nothing filed (file_report is off)."
	if [ -n "$GITHUB_STEP_SUMMARY" ]; then
		echo "Installed on an emulator and opened the report screen; no report filed (file_report off)" >> "$GITHUB_STEP_SUMMARY"
	fi
	exit 0
fi

PKG=com.irondonkey.nvidiator.sidebyside
OUTCOME=""
REF=""
i=0
while [ "$i" -lt 60 ]; do
	# The app writes its outcome to a file as well as the log, so this does not depend on logcat.
	OUTCOME=$(adb shell run-as "$PKG" cat files/last-report.txt 2>/dev/null | tr -d '\r' | head -1 || true)
	if [ -z "$OUTCOME" ]; then
		REF=$(adb logcat -d | grep -o 'REPORT-REF: [A-Z-]*[0-9]*' | head -1 || true)
	else
		REF=$(echo "$OUTCOME" | grep -o 'REF=[A-Z-]*[0-9]*' | head -1 || true)
	fi
	if [ -n "$REF" ]; then
		break
	fi
	i=$((i + 1))
	sleep 5
done

if [ -z "$REF" ]; then
	echo "What the app wrote: [${OUTCOME}]"
	echo "Lines from the app in the whole log:"
	adb logcat -d | grep -i -E 'nvidiator|trampoline' | tail -40 || true
	echo "Anything that crashed:"
	adb logcat -d | grep -A5 'FATAL EXCEPTION' | tail -30 || true
	echo "::error::no report reference came back: the installed app did not file a report"
	exit 1
fi
echo "Installed and filed: $REF"
if [ -n "$GITHUB_STEP_SUMMARY" ]; then
	echo "Installed on an emulator and filed $REF" >> "$GITHUB_STEP_SUMMARY"
fi
