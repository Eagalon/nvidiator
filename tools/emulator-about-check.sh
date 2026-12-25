#!/bin/sh
# Opens the About screen of the installed build and keeps a picture of it.
#
# The screen is reached through the debug trampoline, because AboutActivity is
# android:exported="false" on purpose and the trampoline is the door a device test is given in the
# debug variant. What this proves: the screen opens on a real Android, and what it shows and in
# what order, as a picture someone can look at. What it does not prove: how TalkBack reads the
# order, or that tapping a button opens a browser or Telegram - a screenshot cannot answer either,
# and neither can anything else that runs without a person listening.
set -e

adb wait-for-device

PKG=com.irondonkey.nvidiator.sidebyside
OUT=${ABOUT_SCREENSHOT:-about.png}

# The installed version is worth having in the log beside the picture: a screenshot of a build
# nobody can identify is not evidence of anything.
echo "Installed version: $(grep -oP 'versionName\s*=\s*"\K[^"]+' build.gradle)"

adb logcat -c
adb shell am start -W -n "$PKG/com.irondonkey.nvidiator.DebugTrampoline" --es target about

# The screen is a scrolling column of text and buttons; give it a moment to lay out and speak
# before the picture is taken.
sleep 4
adb exec-out screencap -p > "$OUT"
ls -l "$OUT"

STARTED=$(adb logcat -d -s NvidiatorTrampoline | grep -c 'starting the About screen' || true)
if [ "$STARTED" = "0" ]; then
	adb logcat -d -s NvidiatorTrampoline || true
	echo "::error::the About screen was not started, so the picture is not of it"
	exit 1
fi
echo "About screen started; the picture is $OUT"

if [ -n "$GITHUB_STEP_SUMMARY" ]; then
	echo "About screen: opened on the emulator, screenshot uploaded as about-screen" >> "$GITHUB_STEP_SUMMARY"
fi
