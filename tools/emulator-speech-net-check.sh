#!/bin/sh
# Proves the speech safety net on a device, both ways round.
#
# The net exists because a reader whose service is on but which cannot speak is worse than no
# reader: it holds touch exploration, so the phone answers taps with silence. When there is no voice
# the reader takes itself off and the phone is usable again.
#
# It used to look once, fifteen seconds after the service connected, which took the reader away from
# a phone whose engine was merely slow or cold. On 29 December 2026 it was changed to keep asking,
# to take an engine that answered "I cannot start" as a verdict, to give an engine that never
# answers a minute, to wait for the unlock rather than forget, and to leave alone a reader that is
# speaking through the bundled voice. The judgement lives in SpeechNet and the JVM tests cover all
# of it; this check is the one path a device can reach.
#
#   sh tools/emulator-speech-net-check.sh
#
# What it proves here: with the phone's engine taken away, the reader turns itself off and says why
# in its log; with the engine back, the reader comes on, says it has speech, and is still bound
# twenty-five seconds later. What it cannot prove on an emulator: a slow or cold engine, because
# there is no way to make this image's engine take twenty seconds, and a locked start, because the
# checks run unlocked. Those are the JVM tests in tests/java and nothing here claims otherwise.
set -e

. "$(dirname "$0")/emulator-voice.sh"

adb wait-for-device
PKG=com.irondonkey.nvidiator.sidebyside
SERVICE=com.irondonkey.nvidiator.NvidiatorService
SELF="$PKG/$SERVICE"
ENGINE=com.google.android.tts
NET_LINES='No speech after [0-9]+ s, turning off|The speech engine cannot start, turning off'

service_bound() {
	adb shell dumpsys accessibility 2>/dev/null | grep -i 'bound services' | grep -qi nvidiator
}

restore() {
	adb shell pm enable "$ENGINE" >/dev/null 2>&1 || true
	adb shell settings put secure tts_default_synth "$ENGINE" >/dev/null 2>&1 || true
	adb shell settings put secure enabled_accessibility_services "$SELF" >/dev/null 2>&1 || true
}
trap restore EXIT

ensure_voice
if ! adb shell pm list packages 2>/dev/null | tr -d '\r' | grep -qx "package:$ENGINE"; then
	echo "::error::$ENGINE is not installed on this image, so there is no engine to take away and nothing here is a result about the net."
	exit 1
fi

echo "Taking the phone's speech engine away, so the reader has no voice at all."
adb shell pm disable-user --user 0 "$ENGINE" >/dev/null 2>&1 || true
if ! adb shell pm list packages -d 2>/dev/null | tr -d '\r' | grep -qx "package:$ENGINE"; then
	# Some images only let root disable a package.
	adb root >/dev/null 2>&1 || true
	adb wait-for-device
	sleep 2
	adb shell pm disable-user --user 0 "$ENGINE" >/dev/null 2>&1 || true
fi
if ! adb shell pm list packages -d 2>/dev/null | tr -d '\r' | grep -qx "package:$ENGINE"; then
	echo "::warning::this image would not disable $ENGINE, so the no-engine path could not be reached. Nothing here is a result about the net."
	exit 0
fi
echo "The engine is disabled; the device now has no speech engine."

# From nothing: the app stopped, its log cleared, then the reader switched on the way the checks do.
adb shell am force-stop "$PKG" >/dev/null 2>&1 || true
sleep 2
adb logcat -c >/dev/null 2>&1 || true
adb shell settings put secure accessibility_enabled 1 >/dev/null 2>&1 || true
adb shell settings put secure enabled_accessibility_services "$SELF" >/dev/null 2>&1

net_line=""
secs=0
while [ "$secs" -lt 100 ]; do
	net_line=$(adb logcat -d 2>/dev/null | tr -d '\r' | grep -oE "$NET_LINES" | head -1 || true)
	[ -n "$net_line" ] && break
	secs=$((secs + 1))
	sleep 1
done

if [ -z "$net_line" ]; then
	echo "::error::the reader was given no engine and did not take itself off within a hundred seconds. What the app said:"
	adb logcat -d 2>/dev/null | grep -E 'Nvidiator|TTS' | tail -20 | sed 's/^/  /'
	exit 1
fi
echo "The app took itself off after about ${secs}s: \"$net_line\""

# The act, not only the log line: the platform has to have been told to let the service go.
gone=0
i=0
while [ "$i" -lt 20 ]; do
	if ! service_bound; then
		gone=1
		break
	fi
	i=$((i + 1))
	sleep 1
done
if [ "$gone" -ne 1 ]; then
	echo "::error::the app logged that it was turning itself off, and the platform still has its service bound twenty seconds later."
	adb shell dumpsys accessibility 2>/dev/null | grep -iE 'bound services|enabled services' | head -4 | sed 's/^/  /'
	exit 1
fi
echo "And the platform let it go: the service is no longer bound."

# Now the other way round: the engine back, the reader back, and the net must not fire at all.
echo "Putting the engine back and turning the reader on again."
adb shell pm enable "$ENGINE" >/dev/null 2>&1 || true
adb shell settings put secure tts_default_synth "$ENGINE" >/dev/null 2>&1 || true
adb shell am force-stop "$PKG" >/dev/null 2>&1 || true
sleep 3
adb logcat -c >/dev/null 2>&1 || true
adb shell settings put secure accessibility_enabled 1 >/dev/null 2>&1 || true
adb shell settings put secure enabled_accessibility_services "$SELF" >/dev/null 2>&1

if ! voice_wait_for_speech 30; then
	echo "::error::with the engine back the reader still had no speech, so the second half of this check proved nothing."
	exit 1
fi

# The net first asks at fifteen seconds. A reader that still has its service twenty-five seconds in
# is one the net left alone, which is what a normal fast start has to keep doing.
sleep 25
if ! service_bound; then
	echo "::error::the reader had speech and was still taken off by the net, which is the bug this change was for."
	adb logcat -d 2>/dev/null | grep -E "$NET_LINES" | tail -3 | sed 's/^/  /'
	exit 1
fi
if adb logcat -d 2>/dev/null | grep -qE "$NET_LINES"; then
	echo "::error::the net logged a line even though the engine was ready, so it is deciding on something other than speech."
	adb logcat -d 2>/dev/null | grep -E "$NET_LINES" | tail -3 | sed 's/^/  /'
	exit 1
fi

echo "Speech net check passed: with no engine the reader took itself off and said why, and with the engine back it came on, had speech, and was left alone twenty-five seconds in."
