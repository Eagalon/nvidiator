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

PKG=com.irondonkey.nvidiator.sidebyside

adb wait-for-device
adb shell am force-stop "$PKG"
adb logcat -c
adb shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1 || true

i=0
while [ "$i" -lt 45 ]; do
	if adb logcat -d -s Nvidiator 2>/dev/null | grep -q 'NVDA core ready'; then
		echo "The app is up and its Python core is ready, after $((i * 2)) seconds."
		exit 0
	fi
	i=$((i + 1))
	sleep 2
done

adb logcat -d -s Nvidiator 2>/dev/null | tail -20 || true
echo "::error::the app's Python core did not start within 90 seconds of launching it"
exit 1
