#!/bin/sh
# Leaves the app closed, then running with its Python core up, before a check drives a screen.
#
# Two things went wrong without this, and both were found by runs rather than by thinking:
#
#   1. The check before this one leaves its screen open - the report screen stays up when nothing is
#      filed - and `am start` then delivers the intent to the running top activity instead of
#      creating the debug door, so the screen under test never opens. That is what the update check
#      and the About check both did on the first run after the filing gate was fixed.
#
#   2. A cold app has not started its Python core yet. The update client is Python, so a check that
#      runs a second after launch offers nothing; and the About screen honestly says "Nvidiator's
#      Python modules have not started yet", which is a true picture of the wrong moment.
#
# So: stop it, clear the log, launch it the way a person would, and wait for the core's own line
# before anything else is started.
set -e

# Every adb call is bounded. A device that stops answering used to cost a whole job: on 1 January
# 2027, run 53095004706 printed its last line at 05:38:03 and then sat until it was cancelled at
# 06:17:51, thirty-nine minutes later, because one adb call never returned and nothing in these
# checks had a timeout. ADB_TIMEOUT is seconds per call; the places that legitimately wait for a
# device to appear use their own, longer bound.
ADB_TIMEOUT=${ADB_TIMEOUT:-60}
adb() { command timeout "$ADB_TIMEOUT" adb "$@"; }

PKG=com.irondonkey.nvidiator.sidebyside

timeout 300 adb wait-for-device
adb shell am force-stop "$PKG"
adb logcat -c
# Started by its own activity rather than through monkey: monkey goes quiet when it cannot find a
# launcher, and a silent failure here looked exactly like a core that would not start.
#
# The start's own output is printed rather than swallowed. A run where the app never came up at all
# - no process, no log line - cannot be told from a run where it came up and the core stalled, if
# the one command that launches it says nothing. This is how a silent failure gets read as a slow
# core, and it has now cost several runs.
echo "Starting the app:"
# Through the debug door with target=core, because launching the app does not start Python:
# NvidiatorService starts it when the reader is turned on, and no step in CI enables that service.
# Every earlier "core ready after 0 seconds" was a line left in the log by the install check's own
# launch, not a core this warm-up had brought up.
adb shell am start -W -n "$PKG/com.irondonkey.nvidiator.DebugTrampoline" --es target core \
	|| echo "am start exited $?"
sleep 2
echo "The app's process right after the start:"
adb shell ps -A 2>/dev/null | grep -i nvidiator || echo "  none"

# 150 seconds, not 90: this runs right after the update check has pulled a 120 MB APK through the
# emulator, and on that loaded machine the core has taken far longer than the two seconds it needs
# on an idle one.
i=0
while [ "$i" -lt 75 ]; do
	if adb logcat -d -s Nvidiator 2>/dev/null | grep -q 'NVDA core ready'; then
		echo "The app is up and its Python core is ready, after $((i * 2)) seconds."
		exit 0
	fi
	i=$((i + 1))
	sleep 2
done

echo "Running processes that look like the app:"
adb shell ps -A 2>/dev/null | grep -i nvidiator || true
echo "The app's own log lines:"
adb logcat -d -s Nvidiator 2>/dev/null | tail -20 || true
# Unfiltered, because a run where the app never reached its own logging says nothing at all under
# that tag, and then the only clue left is what the rest of the system logged.
echo "The last lines of the whole log:"
adb logcat -d -t 200 2>/dev/null | tail -200 || true

# The update check cannot run without the core, so for it this is a failure. The About screen opens
# perfectly well without one - its Python line simply says so - so a check that only needs the screen
# asks for --best-effort and carries on, rather than failing over something it does not test.
if [ "${1:-}" = "--best-effort" ]; then
	echo "::notice::the app's Python core did not come up within 150 seconds; carrying on, because this check does not need it"
	exit 0
fi
echo "::error::the app's Python core did not start within 150 seconds of launching it"
exit 1
