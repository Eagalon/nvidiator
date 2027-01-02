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

. "$(dirname "$0")/emulator-a11y.sh"

# The reader needs a voice to stay on; see tools/emulator-voice.sh.
. "$(dirname "$0")/emulator-voice.sh"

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
	# The app was started through the door with its core deliberately absent, and a process in that
	# state does not always pick the service up. Force-stopping it and starting it the way a person
	# does gives it a process that will, which is worth one attempt before calling it a failure.
	echo "The service did not connect in the first wait. Force-stopping the app and starting it normally, then waiting again."
	adb shell am force-stop "$PKG" >/dev/null 2>&1 || true
	sleep 2
	adb shell am start -W -n "$PKG/com.irondonkey.nvidiator.MainActivity" >/dev/null 2>&1 || true
	i=0
	while [ "$i" -lt 25 ]; do
		if adb logcat -d | grep -q "core: accessibility service connected"; then
			echo "Reader on after a normal start: the app's accessibility service connected."
			return 0
		fi
		i=$((i + 1))
		sleep 1
	done
	echo "::error::the reader never came on: the app's accessibility service did not connect, even after a normal start, so there is no tree to read."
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

# What the file actually holds, for the case where the answer is not what was expected. A value of
# "null" is not a missing preference: it is the four letters n-u-l-l written into the file, and the
# difference decides whether the app wrote it or the check invented it.
explain_pref() {
	f=$(prefs_file "$1") || {
		echo "  the preference file has no '$1' entry at all, so nothing was written and nothing is missing."
		return 0
	}
	echo "  what $f holds for '$1':"
	adb shell run-as "$PKG" cat "$f" 2>/dev/null | tr -d '\r' | grep "name=\"$1\"" | sed 's/^/    /'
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

# The accessibility service is the one thing that can start the core before the door speaks: the
# platform starts it, not the intent, and it calls NvdaPy.ensure the moment it is bound. On
# 2 January 2027 that beat the door by 87 milliseconds - "core: ensure: entered" at .809, the
# door's "the core will not start in this process" at .896, Python.start finishing at 14.856 - so
# the screen built with 63 languages and the check's whole premise was gone. A core-less start
# therefore has to have no service to race it, and the service is put back the moment the screen
# has been read.
reader_saved=$(adb shell settings get secure enabled_accessibility_services 2>/dev/null | tr -d '\r')
adb shell settings delete secure enabled_accessibility_services >/dev/null 2>&1
sleep 1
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

# The reader goes back before anything else reads the screen: the checks after this one expect the
# device the way this one found it.
if [ -n "$reader_saved" ] && [ "$reader_saved" != "null" ]; then
	adb shell settings put secure enabled_accessibility_services "$reader_saved" >/dev/null 2>&1
	adb shell settings put secure accessibility_enabled 1 >/dev/null 2>&1
	echo "The reader setting is back: $reader_saved"
fi

case "$built" in
	*fromCore=0*) echo "The language list came back empty from the core, which is the case this check needs." ;;
	*)
		echo "::error::the language list was not empty, so the case the finding is about was never created. The check proves nothing this run."
		# Which of the two it was: the door never set its flag, or the service started the core in
		# the same process before the door could. Both look identical from the outside, and this is
		# the line that tells them apart.
		echo "  the door and the core, from the log:"
		adb logcat -d 2>/dev/null | grep -E "TRAMPOLINE|CORE-OFF|core: ensure|Python.start" | tail -12 | sed 's/^/    /' || true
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
	explain_pref language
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
ensure_voice
# The app has a safety net that takes its accessibility service off when it has no voice at all: an
# engine that answers "I cannot start" is a verdict at fifteen seconds, and one that never answers
# gets a minute. That is right on a phone and it is what a cold emulator engine used to do: the
# service binds, the engine takes longer than the net allows, the net fires, and every dump
# afterwards says "the service is not connected" - which reads like a dead app and is not one.
#
# So the reader is only used once the app has said speech is possible, and if it never does, the
# failure says speech rather than the symptom.
# The first connect on a cold device can lose the race with the engine. One retry, said out loud,
# is enough: the engine is warm by the second attempt, and a second failure is reported as a failure.
reader_on_with_speech() {
	reader_on || return 1
	if voice_wait_for_speech 12; then return 0; fi
	echo "The first connect lost the race with a cold speech engine. Turning the reader off, waiting, and connecting again."
	reader_off
	sleep 3
	reader_on || return 1
	voice_wait_for_speech 20
}

reader_on_with_speech || exit 1
built=$(adb logcat -d -s Settings | grep "SETTINGS-BUILT" | tail -1)
echo "Settings, with the reader on: ${built:-no build line since}"

# The language row is inside the Speech section, and a dump of the top of Settings shows only the
# section buttons - which is what this check read on 27 December 2026, when it failed with "no node
# describes itself as the language spinner" while looking at the wrong screen. So the screen is read
# first, and if the spinner is not on it the section named in the tree is opened and the screen is
# read again. A check that calls the app broken because it opened the wrong screen is worse than no
# check: it teaches everyone to ignore red.
has_spinner() {   # $1 = dump file
	grep -qi 'desc="[^"]*language' "$1"
}

open_section() {   # $1 = section to open, $2 = dump file
	xy=$(python3 - "$1" "$2" <<'PY'
import re, sys
section, path = sys.argv[1], sys.argv[2]
for line in open(path, encoding="utf-8").read().splitlines():
	m = re.search(r'text="([^"]*)"', line)
	d = re.search(r'desc="([^"]*)"', line)
	label = (m.group(1) if m else "") or (d.group(1) if d else "")
	xy = re.search(r"at=(\d+),(\d+)", line)
	if label.strip().lower() == section.lower() and xy:
		print("%s %s" % (xy.group(1), xy.group(2)))
		break
PY
)
	if [ -z "$xy" ]; then
		echo "  the '$1' section is not on this screen either, so it could not be opened"
		return 1
	fi
	echo "Opening the '$1' section at $xy: the language row is inside it."
	adb shell input tap $xy
	sleep 2
	a11y_expect "$2" SettingsActivity || return 1
	return 0
}

a11y_expect /tmp/settings-a11y.txt SettingsActivity || exit 1
if ! has_spinner /tmp/settings-a11y.txt; then
	# General, not Speech. The last run opened Speech and the tree it printed showed exactly what
	# Speech holds: the Synthesizer row and its spinner, and nothing else. The language row is a
	# general setting, so General is where it is looked for first.
	echo "The language row is not on this screen, so the section it lives in is opened first."
	open_section "General" /tmp/settings-a11y.txt || true
fi
# A section is longer than the screen, and the tree holds what is on the screen: the Speech section
# opens on the synthesizer row, with the language row below it. So the list is scrolled a screen at
# a time until the language row comes into sight, three times at most, and the screen it is on is
# printed whether or not it is found.
n=0
while ! has_spinner /tmp/settings-a11y.txt && [ "$n" -lt 3 ]; do
	n=$((n + 1))
	echo "The language row is not on the screen yet; scrolling down (round $n of 3)."
	adb shell input swipe 160 400 160 150
	sleep 1
	a11y_expect /tmp/settings-a11y.txt SettingsActivity || exit 1
done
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
    print("::error::no node describes itself as the language spinner, on the screen this check ended up on")
    print("  the screen it was on: %s" % (lines[0] if lines else "(nothing was read)"))
    print("  the tree held %d lines; here they are, so the next run knows which window it read:" % len(lines))
    for line in lines[:40]:
        print("    %s" % line)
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
a11y_expect /tmp/settings-a11y.txt SettingsActivity || exit 1

# Read again here, not carried from the top of the check: helpers that run in between set variables
# in this same shell, and one of them used to set "before". A value read immediately before it is
# used cannot be replaced by anything but the app.
saved_lang=$(read_pref language)
echo "The saved language just before choosing a row: ${saved_lang:-nothing}"
SAVED_LANG="$saved_lang" python3 - <<'PY'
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

if [ "$chosen" != "$saved_lang" ]; then
	echo "::error::choosing a row overwrote the saved language: it was '$saved_lang' and it is now '$chosen'"
	echo "  That is the guard's job: a selection that carries the value already saved must change nothing."
	explain_pref language
	exit 1
fi

echo "Settings check passed: the saved language survived a visit with an empty list, and a selection event did not overwrite it."


