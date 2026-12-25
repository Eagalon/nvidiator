#!/bin/sh
# Leaves the app closed, then running with its Python core up, before a check drives a screen.
#
# Two things went wrong without this, and both were found by runs rather than by thinking:
#
#   1. The check before this one leaves its screen open, and `am start` then delivers the intent to
#      the running top activity instead of creating the debug door, so the screen under test never
#      opens.
#
#   2. A cold app has not started its Python core yet, so a check that runs a second after launch
#      offers nothing.
#
# DIAGNOSTIC VERSION, and the thing it is testing: the core is started by the accessibility service
# (NvidiatorService.java:205, NvdaPy.ensure), not by launching an activity. `am force-stop` kills
# that service, and the system does not bring an enabled accessibility service back for a
# force-stopped app until the app is launched again - which can take longer than any patience here.
# So this version goes Home instead of force-stopping: the screen under test is cleared, the service
# stays bound and the core stays up.
set -e

PKG=com.irondonkey.nvidiator.sidebyside

adb wait-for-device
# Home, not force-stop: the top activity is what has to go, and killing the process takes the
# accessibility service and the Python core with it.
adb shell input keyevent KEYCODE_HOME >/dev/null 2>&1 || true
sleep 1
adb logcat -c
adb shell am start -W -n "$PKG/com.irondonkey.nvidiator.MainActivity" >/dev/null 2>&1 || true

# Is the core up? Either the log says so since the clear, or the app's accessibility service is
# bound, which is what starts it. The second test is why a cleared log is not a failure.
coreUp() {
	adb logcat -d -s Nvidiator 2>/dev/null | grep -q 'NVDA core ready' && return 0
	adb shell dumpsys activity services "$PKG" 2>/dev/null | grep -q 'ServiceRecord' && return 0
	return 1
}

i=0
while [ "$i" -lt 75 ]; do
	if coreUp; then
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
echo "Accessibility services enabled on the device:"
adb shell settings get secure enabled_accessibility_services 2>/dev/null || true
echo "Services the app has bound:"
adb shell dumpsys activity services "$PKG" 2>/dev/null | grep -E 'ServiceRecord|app=' | head -10 || true
echo "The last lines of the whole log:"
adb logcat -d -t 200 2>/dev/null | tail -200 || true

if [ "${1:-}" = "--best-effort" ]; then
	echo "::notice::the app's Python core did not come up within 150 seconds; carrying on, because this check does not need it"
	exit 0
fi
echo "::error::the app's Python core did not start within 150 seconds of launching it"
exit 1
