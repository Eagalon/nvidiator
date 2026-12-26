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

adb wait-for-device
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
	adb shell am start -n "$PKG/$DOOR" --es target a11ydump >/dev/null 2>&1 || true
	i=0
	while [ "$i" -lt 30 ]; do
		if adb logcat -d -s NvidiatorA11y | grep -q "A11Y: .* nodes,"; then
			break
		fi
		i=$((i + 1))
		sleep 1
	done
	adb logcat -d -s NvidiatorA11y | sed 's/^.*NvidiatorA11y: //' | tr -d '\r' > "$1"
	if [ ! -s "$1" ]; then
		echo "::error::the accessibility tree could not be read: the app's service logged nothing."
		adb logcat -d | grep -i "NvidiatorA11y\|a11y" | tail -10 | sed 's/^/  /'
		return 1
	fi
	return 0
}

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

a11y_dump /tmp/settings-a11y.txt || exit 1
head -1 /tmp/settings-a11y.txt
sed -n 's/.*desc="\([^"]*\)".*/  desc: \1/p' /tmp/settings-a11y.txt | grep -v 'desc: $' | head -10

# The language spinner, by its description, and where to tap it.
python3 - <<'PY'
import re, sys
lines = open("/tmp/settings-a11y.txt", encoding="utf-8").read().splitlines()
sp = None
for line in lines:
    m = re.search(r'desc="([^"]*)"', line)
    if m and "language" in m.group(1).lower():
        sp = line
        break
if sp is None:
    print("::error::no node describes itself as the language spinner")
    print("  the tree held %d lines" % len(lines))
    sys.exit(1)
xy = re.search(r"at=(\d+),(\d+)", sp)
if not xy:
    print("::error::the language spinner has no position in the tree: %s" % sp)
    sys.exit(1)
open("/tmp/spin-xy.txt", "w").write("%s %s\n" % (xy.group(1), xy.group(2)))
print("The language spinner is at %s,%s: %s" % (xy.group(1), xy.group(2), sp.strip()))
PY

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


