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

# Every adb call is bounded. A device that stops answering used to cost a whole job: on 1 January
# 2027, run 53095004706 printed its last line at 05:38:03 and then sat until it was cancelled at
# 06:17:51, thirty-nine minutes later, because one adb call never returned and nothing in these
# checks had a timeout. ADB_TIMEOUT is seconds per call; the places that legitimately wait for a
# device to appear use their own, longer bound.
ADB_TIMEOUT=${ADB_TIMEOUT:-60}
adb() { command timeout "$ADB_TIMEOUT" adb "$@"; }

timeout 300 adb wait-for-device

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
# The screens this check drives are reached through a debug-only door, which exists only in a debug
# build, so this deliberately installs the debug variant. A run with a keystore builds both, and
# the release APK in the same artifact is what gets published - this one is what gets driven. Say
# which file was taken, so "the emulator passed" cannot later be read as "the release build was
# installed".
# The debug variant, by name, and nothing else: the report screen and its door exist only there, so
# any other APK in the artifact is the wrong file rather than a lucky fallback. A fallback here once
# let a harness measure something adjacent to the fact it meant to measure.
APK_COUNT=$(find apks -type f -name '*x86_64*debug*.apk' | wc -l)
if [ "$APK_COUNT" -ne 1 ]; then
	echo "::error::expected exactly one x86_64 debug APK in apks/, found $APK_COUNT. What is there:"
	find apks -type f -name '*.apk' | sort | sed 's/^/  /'
	exit 1
fi
APK=$(find apks -type f -name '*x86_64*debug*.apk')
echo "Installing $APK (the debug variant: the report screen and its debug door only exist there)"
case "$APK" in
  *debug*) ;;
  *) echo "::warning::no debug variant in this artifact, so this check is driving a release build and the screens it needs may not exist" ;;
esac
if [ -z "$APK" ]; then
	echo "::error::no APK in the downloaded artifact"
	exit 1
fi
echo "Installing $APK"
adb install -r "$APK"

PKG=com.irondonkey.nvidiator.sidebyside
adb shell pm list packages | grep -q "$PKG" || {
	echo "::error::the app is not installed"
	exit 1
}
echo "Installed: the package manager lists $PKG."

# The installed build must be the one this run just made. The emulator is created fresh, so there
# should be nothing else to find, but "should" is what this check is for: a stale install would run
# an old app while every check below reported on it as if it were this one.
BUILT_CODE=$(grep -oP 'versionCode\s*=\s*\K[0-9]+' build.gradle | head -1)
INSTALLED_CODE=$(adb shell dumpsys package "$PKG" | grep -m1 'versionCode=' | sed 's/.*versionCode=\([0-9]*\).*/\1/' | tr -d '\r')
if [ -z "$INSTALLED_CODE" ]; then
	echo "::error::the package manager did not report a versionCode for $PKG, so nothing here proves which build is installed"
	exit 1
fi
if [ "$BUILT_CODE" != "$INSTALLED_CODE" ]; then
	echo "::error::the installed build is versionCode $INSTALLED_CODE but this run built $BUILT_CODE: every check below would be testing the wrong app"
	exit 1
fi
echo "Installed versionCode $INSTALLED_CODE, which is the build this run made."

# One install id for every CI run, written before the app's first launch, so the tracker sees one
# device for CI instead of a new one per run. It is a CI value and never a person's: the emulator
# is wiped between runs, so without this every run registers a fresh device, leaves a row on the
# door and posts another line into the developers' group. The app registers as soon as it starts,
# which is why this has to be in place before the first launch.
CI_INSTALL_ID="${CI_INSTALL_ID:-c1c1c1c1-0000-4000-8000-000000000001}"
PREFS=/data/user_de/0/$PKG/shared_prefs/nvidiator.xml
# Written with tee rather than "sh -c 'cat > file'": adb hands the device one command string, and
# the quotes in the second form were eaten by the device's shell, which then tried to run mkdir
# with no arguments. tee takes the file from stdin and needs no quoting at all.
set +e
adb shell run-as "$PKG" mkdir -p "/data/user_de/0/$PKG/shared_prefs"
adb shell run-as "$PKG" tee "$PREFS" >/dev/null <<XML
<?xml version='1.0' encoding='utf-8' standalone='yes' ?>
<map>
    <string name="installId">$CI_INSTALL_ID</string>
</map>
XML
set -e
SEEDED=$(adb shell run-as "$PKG" cat "$PREFS" 2>/dev/null | tr -d '\r' | grep -o "$CI_INSTALL_ID" | head -1)
if [ "$SEEDED" != "$CI_INSTALL_ID" ]; then
	echo "::error::could not give the CI run a fixed install id: the app would register a new device on every run"
	adb shell run-as "$PKG" ls -l "/data/user_de/0/$PKG/shared_prefs" 2>&1 | head -5 || true
	exit 1
fi
echo "The CI install id is in place, so every run is the same device at the tracker."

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

# Every multi-word value is quoted *inside* the argument, so the device's shell keeps it whole. adb
# joins its arguments into one command string and the outer quotes are gone by the time the device
# sees them: that is how every run since the first probe filed a report with the subject "Emulator",
# the first word of "Emulator install check", while the body and the autosend gate that followed it
# never arrived at all.
#
# autosend is also passed first, so that a future argument which splits again cannot leave the gate
# behind it and turn a run that asked for nothing into a ticket.
adb shell am start -W -n \
	com.irondonkey.nvidiator.sidebyside/com.irondonkey.nvidiator.DebugTrampoline \
	--ez autosend "$AUTOSEND" \
	--es kind bug \
	--es subject "'Emulator install check'" \
	--es body "'Filed by the CI emulator from an installed debug build, to prove the path from the app to the tracker.'"

# The app registers as soon as it starts; if it ignored the id seeded above it would have written
# its own, and every run would be a new device at the tracker again.
sleep 3
AFTER=$(adb shell run-as "$PKG" cat "$PREFS" 2>/dev/null | tr -d '\r' | grep -o "$CI_INSTALL_ID" | head -1)
if [ "$AFTER" != "$CI_INSTALL_ID" ]; then
	echo "::error::the app replaced the CI install id, so this run registered a new device"
	adb shell run-as "$PKG" cat "$PREFS" 2>/dev/null | tr -d '\r' | head -20 || true
	exit 1
fi

if [ "$AUTOSEND" = "false" ]; then
	# The screen has to be the one in front, or the app did not open it at all.
	adb shell dumpsys activity activities | grep -m1 'ResumedActivity' || true
	if ! adb shell dumpsys activity activities | grep -q 'com.irondonkey.nvidiator.ReportActivity'; then
		echo "::error::the report screen did not open in the installed app"
		exit 1
	fi
	# ...and nothing may have gone out. The app writes files/last-report.txt when a send finishes, so
	# the file existing here means a report was filed whatever the screen said. This is the check that
	# would have caught the gate not holding on the first run, instead of the tracker catching it
	# seventeen probes later.
	sleep 2
	if adb shell run-as "$PKG" cat files/last-report.txt >/dev/null 2>&1; then
		echo "::error::a report was filed although file_report is off: $(adb shell run-as "$PKG" cat files/last-report.txt 2>/dev/null | tr -d '\r' | head -1)"
		exit 1
	fi
	echo "Installed, and the report screen opened; nothing filed (file_report is off)."
	if [ -n "$GITHUB_STEP_SUMMARY" ]; then
		echo "Installed on an emulator and opened the report screen; no report filed (file_report off)" >> "$GITHUB_STEP_SUMMARY"
	fi
	exit 0
fi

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
