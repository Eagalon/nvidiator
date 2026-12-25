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

echo "Settings check passed: the saved language survived a visit with an empty language list."


