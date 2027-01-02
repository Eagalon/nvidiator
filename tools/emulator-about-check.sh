#!/bin/sh
# Opens the About screen of the installed build, keeps pictures of it, and prints its text in order.
#
# The screen is reached through the debug trampoline, because AboutActivity is
# android:exported="false" on purpose and the trampoline is the door a device test is given in the
# debug variant.
#
# What this proves: the screen opens on a real Android, what it shows and in what order, as pictures
# a person can look at and as the view hierarchy read back from the running app. The screen is
# taller than the display, so the first picture only shows its top; the swipe is what puts the
# buttons in a picture.
#
# What it does not prove: how TalkBack reads the order, that a tap opens a browser or Telegram, or
# that the clipboard fallback works when nothing answers an address. A picture and a hierarchy
# cannot answer any of those; only a person listening can.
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
OUT=${ABOUT_SCREENSHOT:-about}

echo "Installed version: $(grep -oP 'versionName\s*=\s*"\K[^"]+' build.gradle)"

# Every text on screen right now, one per line. uiautomator dumps only what is laid out in the
# window, so this has to run once before and once after the scroll: the buttons below the fold are
# not in the first dump at all.
textNow() {
	adb shell uiautomator dump /sdcard/about-ui.xml >/dev/null 2>&1 || true
	adb shell cat /sdcard/about-ui.xml 2>/dev/null \
		| tr '>' '\n' | grep -o 'text="[^"]*"' | sed 's/^text="//; s/"$//' \
		| sed 's/&#10;/\n/g' | grep -v '^$' || true
}

# Closed, then running with its Python core up: the check before this one leaves a screen open that
# swallows the next intent, and a cold app has not started Python, which both of the screens below
# depend on. tools/emulator-warm-up.sh explains both failures.
sh tools/emulator-warm-up.sh --best-effort

adb logcat -c
adb shell am start -W -n "$PKG/com.irondonkey.nvidiator.DebugTrampoline" --es target about
sleep 4

adb exec-out screencap -p > "$OUT-1-top.png"
textNow > "$OUT-1.txt"

# The addresses are below the fold on a phone-sized screen. A swipe with a duration is a scroll
# rather than a fling, so it lands in the same place every time.
adb shell input swipe 160 560 160 160 400
sleep 2
adb exec-out screencap -p > "$OUT-2-links.png"
textNow > "$OUT-2.txt"

cat "$OUT-1.txt" "$OUT-2.txt" | awk '!seen[$0]++' > "$OUT-order.txt"
echo "Text on the screen, in view-hierarchy order:"
cat "$OUT-order.txt"
ls -l "$OUT"-*.png

STARTED=$(adb logcat -d -s NvidiatorTrampoline | grep -c 'starting the About screen' || true)
if [ "$STARTED" = "0" ]; then
	adb logcat -d -s NvidiatorTrampoline || true
	echo "::error::the About screen was not started, so the pictures are not of it"
	exit 1
fi

# The three addresses are what he asked for, in the order he listed them, so their absence or their
# order is a failure rather than something to notice in a picture later.
FIRST=$(grep -n -m1 'GitHub releases' "$OUT-order.txt" | cut -d: -f1)
SECOND=$(grep -n -m1 'Join the Telegram channel' "$OUT-order.txt" | cut -d: -f1)
THIRD=$(grep -n -m1 'Source code on GitHub' "$OUT-order.txt" | cut -d: -f1)
if [ -z "$FIRST" ] || [ -z "$SECOND" ] || [ -z "$THIRD" ]; then
	echo "::error::the About screen is missing one of the three address buttons (GitHub releases, Join the Telegram channel, Source code on GitHub)"
	exit 1
fi
if [ "$FIRST" -ge "$SECOND" ] || [ "$SECOND" -ge "$THIRD" ]; then
	echo "::error::the three address buttons are not in the order GitHub releases, Join the Telegram channel, Source code on GitHub"
	exit 1
fi
echo "About screen started, and the three address buttons are on it in order."

if [ -n "$GITHUB_STEP_SUMMARY" ]; then
	echo "About screen: opened on the emulator, three address buttons present in order, pictures uploaded as about-screen" >> "$GITHUB_STEP_SUMMARY"
fi
