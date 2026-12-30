#!/bin/sh
# Proves the reader guard on a device, both ways: the sentence it speaks, and the pattern it uses
# when there is no engine to speak with.
#
# The guard exists because the platform sometimes takes the reader's accessibility service away
# while the app's process stays alive, and the person in that state has no speech and cannot read
# anything about it. It watches from the application object, and when the reader was meant to be on
# and is not, it posts a notification with a way back to the accessibility settings and speaks one
# sentence through an engine of its own. If that engine does not start within two seconds it
# vibrates a pattern instead, because a notice nobody can see and nobody can hear is not a notice.
#
#   sh tools/emulator-reader-guard-check.sh
#
# What it proves here: with the engine present, the guard notices a reader that went away without
# the app asking and speaks; with the engine taken away, it notices the same and falls back to the
# pattern. What it cannot prove: a person who turned the reader off in the system's own Settings
# screen stays quiet, because that needs somebody to stand in that screen - the JVM tests hold that
# rule instead.
set -e

. "$(dirname "$0")/emulator-voice.sh"

adb wait-for-device
PKG=com.irondonkey.nvidiator.sidebyside
SERVICE=com.irondonkey.nvidiator.NvidiatorService
SELF="$PKG/$SERVICE"
ENGINE=com.google.android.tts

reader_on() {
	adb shell settings put secure accessibility_enabled 1 >/dev/null 2>&1 || true
	adb shell settings put secure enabled_accessibility_services "$SELF" >/dev/null 2>&1 || true
	i=0
	while [ "$i" -lt 30 ]; do
		if adb logcat -d | grep -q "core: accessibility service connected"; then
			echo "Reader on: the app's accessibility service connected, so the guard knows the reader is wanted."
			return 0
		fi
		i=$((i + 1))
		sleep 1
	done
	echo "::error::the reader never connected, so the guard had nothing to notice. Nothing here is a result about the guard."
	return 1
}

# Taking the setting away is what the platform does when it drops the service, and it is what the
# app cannot tell apart from it: the guard's whole job is to notice this without being told.
reader_away() {
	adb shell settings delete secure enabled_accessibility_services >/dev/null 2>&1 || true
	adb shell settings put secure accessibility_enabled 0 >/dev/null 2>&1 || true
}

wait_for_line() {   # $1 = seconds, $2 = text to find; prints the line and returns 0
	wait_i=0
	while [ "$wait_i" -lt "$1" ]; do
		wait_line=$(adb logcat -d -s NvidiatorGuard 2>/dev/null | tr -d '\r' | grep -F "$2" | head -1 || true)
		if [ -n "$wait_line" ]; then
			echo "$wait_line"
			return 0
		fi
		wait_i=$((wait_i + 1))
		sleep 1
	done
	return 1
}

restore() {
	adb shell pm enable "$ENGINE" >/dev/null 2>&1 || true
	adb shell settings put secure tts_default_synth "$ENGINE" >/dev/null 2>&1 || true
}
trap restore EXIT

# --- part one: the engine is there, so the sentence is spoken ------------------------------------

echo "=== part one: the reader goes away with the speech engine working ==="
ensure_voice
adb shell am force-stop "$PKG" >/dev/null 2>&1 || true
sleep 2
adb logcat -c >/dev/null 2>&1 || true
reader_on || exit 1
voice_wait_for_speech 20 || exit 1

echo "Taking the reader away the way the platform does, without the app asking."
reader_away

if ! line=$(wait_for_line 40 "spoke the notice"); then
	echo "::error::the reader went away and the guard said nothing within forty seconds. What the app logged:"
	adb logcat -d | grep -E 'Nvidiator|NvidiatorGuard' | tail -20 | sed 's/^/  /'
	exit 1
fi
echo "The guard spoke: $line"

# The notification is the part a person can come back to later. Android 13 and later show nothing
# without the permission, and the guard says which happened rather than failing quietly, so both
# answers are a result - but which one it was has to be said out loud.
if adb logcat -d -s NvidiatorGuard 2>/dev/null | grep -q "posted the notice"; then
	echo "And it posted the notification, which is the way back to the accessibility settings."
elif adb logcat -d -s NvidiatorGuard 2>/dev/null | grep -q "notifications are not permitted"; then
	echo "The notification was refused by the platform because the permission is not granted on this image, and the guard said so: the sentence was the notice."
else
	echo "::warning::the guard spoke but neither notification line is in the log, so whether the notification appeared is not proved by this run."
fi

# --- part two: no engine, so the pattern is felt --------------------------------------------------

echo "=== part two: the same, with the speech engine taken away ==="
adb shell pm disable-user --user 0 "$ENGINE" >/dev/null 2>&1 || true
if ! adb shell pm list packages -d 2>/dev/null | tr -d '\r' | grep -qx "package:$ENGINE"; then
	adb root >/dev/null 2>&1 || true
	adb wait-for-device
	sleep 2
	adb shell pm disable-user --user 0 "$ENGINE" >/dev/null 2>&1 || true
fi
if ! adb shell pm list packages -d 2>/dev/null | tr -d '\r' | grep -qx "package:$ENGINE"; then
	echo "::warning::this image would not disable $ENGINE, so the pattern path could not be reached. Nothing here is a result about it."
	exit 0
fi

adb shell am force-stop "$PKG" >/dev/null 2>&1 || true
sleep 2
adb logcat -c >/dev/null 2>&1 || true
# The reader has to be wanted before it can be missed, and the speech net takes the reader away by
# itself fifteen seconds after a connect with no voice - so the setting goes within a few seconds,
# which is what the platform does anyway.
reader_on || exit 1
reader_away

if ! line=$(wait_for_line 40 "felt the pattern"); then
	echo "::error::with no engine the guard neither spoke nor made the pattern felt within forty seconds. What the app logged:"
	adb logcat -d | grep -E 'Nvidiator|NvidiatorGuard' | tail -20 | sed 's/^/  /'
	exit 1
fi
echo "The guard made the pattern felt: $line"

restore
echo "Reader guard check passed: with an engine the guard spoke when the reader went away without the app asking, and with no engine it made a pattern felt instead."
