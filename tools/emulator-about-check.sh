#!/bin/sh
# Opens the About screen of the installed build, keeps pictures of it, and prints its text in order.
#
# The screen is reached through the debug trampoline, because AboutActivity is
# android:exported="false" on purpose and the trampoline is the door a device test is given in the
# debug variant.
#
# What this proves: the screen opens on a real Android, what it shows, and in what order, both as
# pictures a person can look at and as the view hierarchy read back from the running app. The
# screen is taller than the display, so one screenshot only ever shows the top of it; the swipes
# are what put the buttons in a picture.
#
# What it does not prove: how TalkBack reads the order, that a tap opens a browser or Telegram, or
# that the clipboard fallback works when nothing answers an address. A screenshot and a hierarchy
# cannot answer any of those; only a person listening can.
set -e

adb wait-for-device

PKG=com.irondonkey.nvidiator.sidebyside
OUT=${ABOUT_SCREENSHOT:-about}

# The installed version is worth having in the log beside the pictures: a picture of a build nobody
# can identify is not evidence of anything.
echo "Installed version: $(grep -oP 'versionName\s*=\s*"\K[^"]+' build.gradle)"

adb logcat -c
adb shell am start -W -n "$PKG/com.irondonkey.nvidiator.DebugTrampoline" --es target about

# The screen is a scrolling column of text and buttons; give it a moment to lay out and speak
# before the first picture is taken.
sleep 4
adb exec-out screencap -p > "$OUT-1-top.png"

# Every text and button on the screen, in the order the view hierarchy holds them, including the
# ones below the fold. This is the order a screen reader walks, which is the thing a picture of the
# top of the screen cannot show.
adb shell uiautomator dump /sdcard/about-ui.xml >/dev/null 2>&1 || true
adb shell cat /sdcard/about-ui.xml 2>/dev/null | tr '>' '\n' | grep -o 'text="[^"]*"' | sed 's/^text="//; s/"$//' | grep -v '^$' > "$OUT-order.txt" || true
echo "Text on the screen, in view-hierarchy order:"
cat "$OUT-order.txt" 2>/dev/null || true

# The addresses are below the fold on a phone-sized screen, so scroll to them and keep that too.
adb shell input swipe 160 560 160 160
sleep 2
adb exec-out screencap -p > "$OUT-2-links.png"
adb shell input swipe 160 560 160 160
sleep 2
adb exec-out screencap -p > "$OUT-3-more.png"
ls -l "$OUT"-*.png

STARTED=$(adb logcat -d -s NvidiatorTrampoline | grep -c 'starting the About screen' || true)
if [ "$STARTED" = "0" ]; then
	adb logcat -d -s NvidiatorTrampoline || true
	echo "::error::the About screen was not started, so the pictures are not of it"
	exit 1
fi

# The three addresses are what he asked for, so their absence is a failure rather than something to
# notice in a picture later.
for want in "GitHub releases" "Join the Telegram channel" "Source code on GitHub"; do
	if ! grep -qF "$want" "$OUT-order.txt" 2>/dev/null; then
		echo "::error::the About screen has no \"$want\" button"
		exit 1
	fi
done
echo "About screen started, and all three address buttons are on it."

if [ -n "$GITHUB_STEP_SUMMARY" ]; then
	echo "About screen: opened on the emulator, three address buttons present, screenshots uploaded as about-screen" >> "$GITHUB_STEP_SUMMARY"
fi
