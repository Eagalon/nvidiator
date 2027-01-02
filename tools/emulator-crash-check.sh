#!/bin/sh
# Crashes the installed debug build on purpose, then reads what the app left behind.
#
# The first signed build crashed when OK was pressed in an add-on's settings, and there was no way
# to find out why: an uncaught exception took the process with it and left only logcat, which a
# person on a phone cannot read. CrashLog now writes the stack, the last log lines and what the
# build is into the app's own files, and offers to send it on the next start. This proves all of
# that on a real Android instead of hoping for it:
#
#   1. the debug door crashes the app with a known exception;
#   2. the process really dies, so the crash was not swallowed;
#   3. files/crash-last.txt holds that exception, a stack, the last log lines and the build;
#   4. the next start offers to send it, and says so in the log.
#
# Nothing is sent: the offer is a notification, and a report only leaves the phone when a person
# taps it and presses Send.
set -e

# Every adb call is bounded. A device that stops answering used to cost a whole job: on 1 January
# 2027, run 53095004706 printed its last line at 05:38:03 and then sat until it was cancelled at
# 06:17:51, thirty-nine minutes later, because one adb call never returned and nothing in these
# checks had a timeout. ADB_TIMEOUT is seconds per call; the places that legitimately wait for a
# device to appear use their own, longer bound.
ADB_TIMEOUT=${ADB_TIMEOUT:-60}
adb() { command timeout "$ADB_TIMEOUT" adb "$@"; }

timeout 300 adb wait-for-device
PKG=com.irondonkey.nvidiator.sidebyside
DOOR=com.irondonkey.nvidiator.DebugTrampoline
WHY="Deliberate crash from the debug door, for the crash report check"

echo "Crashing the app on purpose through the debug door."
# The update check runs before this one and leaves the app alive on its own screen, and a start
# aimed at a package that is already running on top is delivered to the top activity instead of
# the door: "intent has been delivered to currently running top-most instance". The door then
# never runs, nothing crashes, and this check used to report that as a crash the app swallowed.
# Stopping the package first makes the door a fresh launch every time.
adb shell am force-stop "$PKG"
adb logcat -c
adb shell am start -W -n "$PKG/$DOOR" --es target crash --es why "'$WHY'"

# The door says it is about to crash. Without that line there is no crash to look for, and the
# two failures must not be reported as one: "the door never ran" is a broken harness, "the app
# survived" is a broken app.
i=0
while [ "$i" -lt 15 ]; do
	if adb logcat -d -s NvidiatorTrampoline | grep -q "crashing on purpose"; then
		break
	fi
	i=$((i + 1))
	sleep 1
done
if ! adb logcat -d -s NvidiatorTrampoline | grep -q "crashing on purpose"; then
	echo "::error::the door never ran, so nothing was crashed. What the app logged:"
	adb logcat -d | grep -i "trampoline\|top-most\|Activity not started" | tail -20 | sed 's/^/  /'
	exit 1
fi

i=0
while [ "$i" -lt 30 ]; do
	if [ -z "$(adb shell pidof "$PKG" 2>/dev/null | tr -d '\r')" ]; then
		break
	fi
	i=$((i + 1))
	sleep 1
done
if [ -n "$(adb shell pidof "$PKG" 2>/dev/null | tr -d '\r')" ]; then
	echo "::error::the app is still running after a crash it was told to have. What the app logged:"
	adb logcat -d -s NvidiatorTrampoline NvidiatorCrash AndroidRuntime | tail -40 | sed 's/^/  /'
	exit 1
fi
echo "The app died, as a crash should, after $i seconds."

# The app keeps its files in device-protected storage, the area that can be read before the first
# unlock, so the path is not the one run-as starts in. Both are tried and the log says which worked.
CRASH=$(adb shell run-as "$PKG" cat files/crash-last.txt 2>/dev/null | tr -d '\r')
if [ -n "$CRASH" ]; then
	echo "The crash file was read from files/crash-last.txt."
else
	CRASH=$(adb shell run-as "$PKG" cat "/data/user_de/0/$PKG/files/crash-last.txt" 2>/dev/null | tr -d '\r')
	[ -z "$CRASH" ] || echo "The crash file was read from /data/user_de/0/$PKG/files/crash-last.txt."
fi
if [ -z "$CRASH" ]; then
	echo "::error::no crash file was written. What the app's files hold:"
	adb shell run-as "$PKG" ls -la files 2>/dev/null | sed 's/^/  /' || true
	adb shell run-as "$PKG" ls -la "/data/user_de/0/$PKG/files" 2>/dev/null | sed 's/^/  /' || true
	exit 1
fi

fail=0
for want in "$WHY" "java.lang.RuntimeException" "--- stack ---" "--- last log lines ---" "at com.irondonkey.nvidiator" "Version: " "Android: "; do
	# -- before the pattern: these strings begin with "---", and without it grep reads them as
	# options, matches nothing, and reports a crash file that is complete as missing its sections.
	if printf '%s' "$CRASH" | grep -qF -- "$want"; then
		echo "The crash file has: $want"
	else
		echo "::error::the crash file does not have: $want"
		fail=1
	fi
done
if [ "$fail" != "0" ]; then
	echo "The crash file said:"
	printf '%s\n' "$CRASH" | head -40 | sed 's/^/  /'
	exit 1
fi
echo "The crash file is $(printf '%s' "$CRASH" | wc -c) characters."

echo "How the crash was taken:"
adb logcat -d -s NvidiatorCrash AndroidRuntime | grep -iE "handler|kill|uncaught|FATAL" | head -6 | sed 's/^/  /'

# The offer: the next start notices the crash and puts a notification up. Starting the core is the
# cheapest way to start the app without opening a screen. The notification permission is granted
# here because nothing on an emulator ever grants it: on a phone it is the prompt a person answers.
adb shell pm grant "$PKG" android.permission.POST_NOTIFICATIONS >/dev/null 2>&1 || true
adb logcat -c
adb shell am start -W -n "$PKG/$DOOR" --es target core >/dev/null
i=0
while [ "$i" -lt 30 ]; do
	if adb logcat -d -s NvidiatorCrash | grep -q "CRASH-OFFER: offered"; then
		break
	fi
	i=$((i + 1))
	sleep 1
done
if adb logcat -d -s NvidiatorCrash | grep -q "CRASH-OFFER: offered"; then
	echo "The next start offered to send it: $(adb logcat -d -s NvidiatorCrash | grep 'CRASH-OFFER: offered' | tail -1)"
else
	echo "::error::the app started again but did not offer the crash report. The crash log said:"
	adb logcat -d -s NvidiatorCrash | tail -20 | sed 's/^/  /'
	exit 1
fi

echo "Crash report check passed: written, readable, and offered on the next start."
