#!/bin/sh
# Opens Settings with no core, and reads the saved language before and after.
#
# The audit's worst finding, and nobody had reported it: SettingsActivity seeded the language
# spinner at index 0. When the core is slow or failed the language list comes back empty, the only
# entry is "Default", the spinner's own selection callback fires on layout, and the handler wrote
# "" as the language and saved it - permanently. The screen looks fine while the setting changes
# underneath, which is why this check reads the saved preference and not the screen.
#
# What it proves, in order:
#   1. the reader works: a language written by the door is read back from the preference file;
#   2. the condition is real: Settings builds with 0 languages from the core (the empty list);
#   3. the saved language survives the visit: fr_FR before, fr_FR after.
#
# It needs no add-on and no network. The core is kept from starting with the door's --ez noCore,
# because on the emulator it would otherwise come up and fill the list, and then the check would
# pass without ever creating the case it exists to test.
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
DOORLOG=NvidiatorTrampoline
WANT=fr_FR

# The preferences live in the app's private storage, and the app keeps its files in the
# device-protected area, so both places are tried and the log says which answered.
prefs_file() {
	for f in "shared_prefs/nvidiator.xml" "/data/user_de/0/$PKG/shared_prefs/nvidiator.xml"; do
		if adb shell run-as "$PKG" cat "$f" 2>/dev/null | tr -d '\r' | grep -q "<string name=\"$1\">"; then
			echo "$f"
			return 0
		fi
	done
	return 1
}

# The accessibility tree, read the way a screen reader reads it: the app's own accessibility
# service dumps the active window's nodes into the log. The emulator's uiautomator dump reported this
# app's nodes with none of their descriptions, which is why the checks use this instead.
a11y_dump() {   # $1 = file to write the lines to
	adb logcat -c
	door=$(adb shell am broadcast -a com.irondonkey.nvidiator.DUMP -p "$PKG" 2>&1 | tr -d '\r' | tail -2)
	i=0
	while [ "$i" -lt 30 ]; do
		if adb logcat -d -s NvidiatorA11y | grep -q "A11Y: "; then
			break
		fi
		i=$((i + 1))
		sleep 1
	done
	adb logcat -d -s NvidiatorA11y | sed 's/^.*NvidiatorA11y: //' | tr -d '\r' > "$1"
	if [ ! -s "$1" ]; then
		echo "::error::the accessibility tree could not be read: the app's service logged nothing."
		echo "  the broadcast answered: $door"
		echo "  the app's process: $(adb shell pidof "$PKG" 2>/dev/null | tr -d '\r')"
		adb logcat -d | grep -iE "NvidiatorA11y|NvidiatorTrampoline|AndroidRuntime|accessibilit" \
			| tail -20 | sed 's/^/  /'
		return 1
	fi
	return 0
}

# The tree a screen reader reads exists only while a reader is on, and nothing in the app turns
# itself on: a person does it in Settings, Accessibility. So the check does the same, and puts the
# device back the way it found it afterwards. The app logs "core: accessibility service connected"
# when it connects, which is what there is to wait for.
# The component is the app id, then the class's own package: the class keeps the source package
# while the installed application id carries the flavour suffix. Writing "$PKG/$PKG.NvidiatorService"
# here named a class that does not exist, so the platform listed the service as enabled, bound
# nothing at all ("Bound services:{}"), and every dump after that had no tree to read.
SERVICE=com.irondonkey.nvidiator.NvidiatorService
SELF="$PKG/$SERVICE"
reader_before=""
reader_on() {
	reader_before=$(adb shell settings get secure enabled_accessibility_services | tr -d '\r')
	adb logcat -c
	adb shell settings put secure enabled_accessibility_services "$SELF" >/dev/null 2>&1
	adb shell settings put secure accessibility_enabled 1 >/dev/null 2>&1
	i=0
	while [ "$i" -lt 25 ]; do
		if adb logcat -d | grep -q "core: accessibility service connected"; then
			echo "Reader on: the app's accessibility service connected."
			return 0
		fi
		i=$((i + 1))
		sleep 1
	done
	# A service the platform lists as enabled but never binds gives no tree at all, so being listed
	# is not evidence and is not accepted as any. The first version of this helper did accept it,
	# printed "the platform lists the service as enabled", and every dump after that said nothing.
	echo "::error::the reader never came on: the app's accessibility service did not connect, so there is no tree to read."
	echo "  what the platform says about it:"
	echo "  it was asked for $SELF"
	adb shell dumpsys accessibility 2>/dev/null | grep -i "nvidiator\|enabled services\|bound" | head -8 | sed 's/^/    /'
	adb logcat -d | grep -i "accessibilit" | tail -8 | sed 's/^/  /'
	return 1
}
reader_off() {
	if [ -n "$reader_before" ] && [ "$reader_before" != "null" ]; then
		adb shell settings put secure enabled_accessibility_services "$reader_before" >/dev/null 2>&1
	else
		adb shell settings delete secure enabled_accessibility_services >/dev/null 2>&1
		adb shell settings put secure accessibility_enabled 0 >/dev/null 2>&1
	fi
}
trap reader_off EXIT

read_pref() {
	f=$(prefs_file "$1") || return 1
	adb shell run-as "$PKG" cat "$f" 2>/dev/null | tr -d '\r' \
		| sed -n "s#.*<string name=\"$1\">\([^<]*\)</string>.*#\1#p"
}

write_pref() {
	adb shell am start -W -n "$PKG/$DOOR" --es target setpref --es key "$1" --es value "$2" >/dev/null
}

echo "Reading and writing the saved language through the app's own preference file."
adb shell am force-stop "$PKG"
write_pref language en_GB
got=$(read_pref language)
if [ "$got" != "en_GB" ]; then
	echo "::error::the check cannot read the preference it just wrote: wanted en_GB, read '$got'. Nothing below would mean anything."
	exit 1
fi
echo "The reader works: wrote en_GB and read en_GB back."

write_pref language "$WANT"
before=$(read_pref language)
if [ "$before" != "$WANT" ]; then
	echo "::error::could not set the saved language: wanted $WANT, read '$before'"
	exit 1
fi
echo "Saved language before opening Settings: $before"

adb shell am force-stop "$PKG"
adb logcat -c
echo "Opening Settings with no core, which is what an empty language list looks like."
adb shell am start -W -n "$PKG/$DOOR" --es target settings --ez noCore true >/dev/null

i=0
while [ "$i" -lt 40 ]; do
	if adb logcat -d -s Settings | grep -q "SETTINGS-BUILT"; then
		break
	fi
	i=$((i + 1))
	sleep 1
done
built=$(adb logcat -d -s Settings | grep "SETTINGS-BUILT" | tail -1)
if [ -z "$built" ]; then
	echo "::error::Settings never finished building, so nothing was tested. What it logged:"
	adb logcat -d -s Settings "$DOORLOG" | tail -20 | sed 's/^/  /'
	exit 1
fi
echo "Settings built: $built"

case "$built" in
	*fromCore=0*) echo "The language list came back empty from the core, which is the case this check needs." ;;
	*)
		echo "::error::the language list was not empty, so the case the finding is about was never created. The check proves nothing this run."
		exit 1
		;;
esac

# A moment, because the app writes preferences with apply() and the file is read from outside it.
sleep 3
adb shell am force-stop "$PKG"
after=$(read_pref language)
echo "Saved language after opening Settings: $after"

if [ "$after" != "$before" ]; then
	echo "::error::Settings changed a language nobody chose: it was '$before' and it is now '$after'"
	echo "  The screen looked fine. The preference underneath did not."
	exit 1
fi

echo "Opening Settings changed nothing, which is what the fix is for."

# The second half: a selection event that carries the value already saved must not change it.
#
# This is the guard's own job, and it is what the finding is really about. On the broken tree the
# spinner was seeded at row 0, so the row it offered was "Default" - and its callback wrote "" as
# the language, losing the saved value on a selection the person never meant to make. Here the
# screen is opened again, the language row is chosen the way a person chooses it, and the saved
# value is read afterwards: it must be the same one. A guard that only exists on paper would let
# this overwrite it.
echo "Opening Settings again and choosing the language row the way a person does."
adb shell am force-stop "$PKG"
adb logcat -c
adb shell am start -W -n "$PKG/$DOOR" --es target settings --ez noCore true >/dev/null

i=0
while [ "$i" -lt 40 ]; do
	if adb logcat -d -s Settings | grep -q "SETTINGS-BUILT"; then
		break
	fi
	i=$((i + 1))
	sleep 1
done
if ! adb logcat -d -s Settings | grep -q "SETTINGS-BUILT"; then
	echo "::error::Settings never finished building the second time, so the selection was not tried."
	exit 1
fi
sleep 2

# The list has to stay empty for this to be the case the finding is about, and the door's noCore
# keeps the core from starting in the process the service joins, so turning the reader on does not
# fill it. Without a reader there is no tree, and without a tree there is nothing to choose.
reader_on || exit 1
built=$(adb logcat -d -s Settings | grep "SETTINGS-BUILT" | tail -1)
echo "Settings, with the reader on: ${built:-no build line since}"

a11y_dump /tmp/settings-a11y.txt || exit 1
head -1 /tmp/settings-a11y.txt
sed -n 's/.*desc="\([^"]*\)".*/  desc: \1/p' /tmp/settings-a11y.txt | grep -v 'desc: $' | head -10

# The language spinner, by its description, and where to tap it.
#
# Since v0.2 the settings screen is a list of categories, so the spinner is behind "General" and
# not on the screen the app opens. This check used to look only at that first screen and report
# "no node describes itself as the language spinner" (run 53095004706, 1 January 2027), which read
# as an accessibility defect in the app and was a stale check: the spinner does carry a
# description, it was simply one level in. So the check looks, and if what is in front of it is
# the category list it opens General and looks again.
#
# Exit 0 means the spinner's position is in /tmp/spin-xy.txt, 2 means the category list is up and
# General's position is in /tmp/cat-xy.txt, 1 means neither was there.
find_spinner() {
python3 - <<'FINDSPINNER'
import re, sys
lines = open("/tmp/settings-a11y.txt", encoding="utf-8").read().splitlines()

def at(line):
    m = re.search(r"at=(\d+),(\d+)", line)
    return (m.group(1), m.group(2)) if m else None

for line in lines:
    # The name is in the description on every build seen so far, and in the text on none; both are
    # read so a future node that puts it in text still matches.
    m = re.search(r'desc="([^"]*)"', line) or re.search(r'text="([^"]*)"', line)
    if m and "language" in m.group(1).lower() and ("requires restart" in m.group(1).lower()
                                                   or "spinner" in line.lower()):
        p = at(line)
        if p is None:
            print("::error::the language spinner has no position in the tree: %s" % line)
            sys.exit(1)
        open("/tmp/spin-xy.txt", "w").write("%s %s\n" % p)
        print("The language spinner is at %s,%s: %s" % (p[0], p[1], line.strip()))
        sys.exit(0)

# Not on this screen. If this is the category list, General is the door to the panel it is on.
for line in lines:
    m = re.search(r'text="([^"]*)"', line)
    if m and m.group(1).strip().lower() == "general":
        p = at(line)
        if p is not None:
            open("/tmp/cat-xy.txt", "w").write("%s %s\n" % p)
            print("This is the category list; General is at %s,%s" % p)
            sys.exit(2)

print("::error::no node describes itself as the language spinner, and no General category to open either")
print("  the tree held %d lines; here they are, so the next run knows which window it read:" % len(lines))
for line in lines[:40]:
    print("    %s" % line)
sys.exit(1)
FINDSPINNER
}

# found is reset before the second look. It was not, so a spinner that was found on the panel the
# General category opened still carried the earlier "2" from the category list and the check
# reported that it could not reach a spinner it had just printed the position of (runs 53255242469
# and 53258223604, 2 January 2027).
found=0
find_spinner || found=$?
if [ "$found" -eq 2 ]; then
	adb shell input tap $(cat /tmp/cat-xy.txt)
	sleep 3
	a11y_dump /tmp/settings-a11y.txt || exit 1
	found=0
	find_spinner || found=$?
fi
if [ "$found" -ne 0 ]; then
	echo "::error::the language spinner could not be reached: the General category was opened and the panel it built has no node describing itself as the language spinner"
	exit 1
fi

adb shell input tap $(cat /tmp/spin-xy.txt)
sleep 2
a11y_dump /tmp/settings-a11y.txt || exit 1

SAVED_LANG="$before" python3 - <<'PY'
import os, re, sys

# The row to choose is the one carrying the saved language when the list offers it: choosing the
# value that is already saved must change nothing, and that is the guard's whole job. When the list
# does not offer it - the broken case, where only "Default" is there - the first row is chosen,
# because that is the only thing the person could have picked.
saved = os.environ.get("SAVED_LANG", "")
rows = []
for line in open("/tmp/settings-a11y.txt", encoding="utf-8").read().splitlines():
    m = re.search(r'text="([^"]*)"', line)
    d = re.search(r'desc="([^"]*)"', line)
    label = (m.group(1) if m else "") or (d.group(1) if d else "")
    xy = re.search(r"at=(\d+),(\d+)", line)
    if not label or not xy:
        continue
    if "language" in label.lower():
        continue
    rows.append((int(xy.group(1)), int(xy.group(2)), label))
if not rows:
    print("::error::the language list did not open, so no row could be chosen")
    print("  the tree held no labelled node with a position")
    sys.exit(1)
pick = None
if saved:
    for r in rows:
        if saved in r[2]:
            pick = r
            break
if pick is None:
    pick = rows[0]
    print("The list does not offer the saved language (%r); it offers %r"
          % (saved, [r[2] for r in rows][:6]))
else:
    print("The list offers the saved language: %r" % (pick[2],))
open("/tmp/row-xy.txt", "w").write("%d %d\n" % (pick[0], pick[1]))
print("Choosing the row at %d,%d" % (pick[0], pick[1]))
PY

adb shell input tap $(cat /tmp/row-xy.txt)
sleep 3
adb shell am force-stop "$PKG"
chosen=$(read_pref language)
echo "Saved language after choosing a row: $chosen"

if [ "$chosen" != "$before" ]; then
	echo "::error::choosing a row overwrote the saved language: it was '$before' and it is now '$chosen'"
	echo "  That is the guard's job: a selection that carries the value already saved must change nothing."
	exit 1
fi

echo "Settings check passed: the saved language survived a visit with an empty list, and a selection event did not overwrite it."


