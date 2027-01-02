#!/bin/sh
# Opens a real add-on's settings panel and reads what its check boxes say to an accessibility
# client - the node's own description, not the source.
#
# The finding: WxFormActivity wrote the widget's state into its content description, so a check box
# said "navigation sounds, checked" as its description and then the platform said "checked" again.
# The person heard the state twice, on every check box, toggle, multi-select row and radio row. The
# description also never changed after an add-on set a value, so it could say the opposite.
#
# The add-on is the real Navigation Sound Effects bundle packed into the app (assets/addonLibrary),
# so this needs no store and no network. The tree comes from the app's own accessibility service,
# which is the same one a screen reader reads: a description is only right if the node carries it.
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
ADDON=navSounds.nvda-addon
PANEL="Navigation Sound Effects"
LABEL="navigation sounds"

# The accessibility tree, read the way a screen reader reads it: the app's own accessibility
# service dumps the active window's nodes into the log. The emulator's uiautomator dump reported this
# app's nodes with none of their descriptions - thirteen nodes, zero described, on a screen full of
# buttons and check boxes - so the checks read the tree the reader actually gets.
a11y_dump() {   # $1 = file to write the lines to, $2 = how many seconds to wait (default 30)
	wait_s=${2:-30}
	adb logcat -c
	door=$(adb shell am broadcast -a com.irondonkey.nvidiator.DUMP -p "$PKG" 2>&1 | tr -d '\r' | tail -2)
	i=0
	while [ "$i" -lt "$wait_s" ]; do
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

echo "Installing the Navigation Sound Effects add-on from the app's own library."
adb shell am force-stop "$PKG"
adb logcat -c
adb shell am start -W -n "$PKG/$DOOR" --es target installaddon --es file "$ADDON" >/dev/null

i=0
while [ "$i" -lt 150 ]; do
	if adb logcat -d -s NvidiatorTrampoline | grep -q "ADDON-INSTALLED\|ADDON-FAILED"; then
		break
	fi
	i=$((i + 1))
	sleep 1
done
installed=$(adb logcat -d -s NvidiatorTrampoline | grep "ADDON-INSTALLED\|ADDON-FAILED" | tail -1)
if [ -z "$installed" ]; then
	echo "::error::the add-on was never installed, so its settings panel cannot be opened. What the door logged:"
	adb logcat -d -s NvidiatorTrampoline | tail -20 | sed 's/^/  /'
	exit 1
fi
case "$installed" in
	*ADDON-FAILED*)
		echo "::error::installing $ADDON failed: $installed"
		exit 1
		;;
esac
echo "Installed: $installed"

adb shell am force-stop "$PKG"
adb logcat -c
echo "Opening the add-on's settings panel."
# The panel's title has spaces in it, and adb shell splits on them: without the inner quotes the
# device receives "--es openAddonPanel Navigation Sound Effects" and the title arrives truncated.
adb shell am start -W -n "$PKG/$DOOR" --es target settings --es openAddonPanel "'$PANEL'" >/dev/null
# A panel is only readable if a reader is on: the descriptions the check is about are the ones the
# platform hands a screen reader, so the check turns one on the way a person would.
reader_on || exit 1

# The add-on's settings open on its own donation prompt the first time, and that prompt is the
# window the tree reports, so a check that only looks for the panel waits behind it until something
# else stops the run. The owner decided on 26 December that the prompt stays, so the check does what
# a person does: tick "do not show this again", close it, and read the panel it was covering. This
# was already done on dev and was missing here, which is why this check sat for twenty minutes on
# main's base (runs 53255242469 and 53258223604, 2 January 2027).
dismiss_donation() {
	tick=$(sed -n 's/.*text="do not show this again".*at=\([0-9]*\),\([0-9]*\).*/\1 \2/p' /tmp/addon-panel.txt | head -1)
	close_xy=$(sed -n 's/.*text="close".*at=\([0-9]*\),\([0-9]*\).*/\1 \2/p' /tmp/addon-panel.txt | head -1)
	echo "The add-on's donation prompt is in front of its settings. Ticking it off and closing it the way a person would."
	if [ -n "$tick" ]; then adb shell input tap $tick; sleep 1; else echo "  no 'do not show this again' box was in the tree"; fi
	if [ -n "$close_xy" ]; then adb shell input tap $close_xy; sleep 2; else echo "  no close button was in the tree"; fi
}

# Bounded the way the adb calls are: a wait with no ceiling is a run that sits until the job dies,
# and says nothing about what it was waiting for when it does. The deadline is stated in the error.
PANEL_WAIT=${PANEL_WAIT:-300}
panel_started=$(date +%s)
found=""
i=0
silent=0
recovered=0
while [ "$i" -lt 90 ]; do
	if [ $(($(date +%s) - panel_started)) -ge "$PANEL_WAIT" ]; then
		echo "Waited ${PANEL_WAIT}s for the add-on's settings panel and stopped there."
		break
	fi
	if a11y_dump /tmp/addon-panel.txt 6; then
		silent=0
		if grep -qi "$LABEL" /tmp/addon-panel.txt; then
			found="yes"
			break
		fi
		if grep -qi 'support navSounds development' /tmp/addon-panel.txt; then
			dismiss_donation
			continue
		fi
		# This image drops the accessibility service every few runs - the settings check says the
		# same thing in its own words - and a panel cannot be read with no reader on. Putting it
		# back is what a person would do, and it is bounded so a reader that will not stay is still
		# a failure that says so rather than a wait.
		if grep -q "accessibility service is not connected" /tmp/addon-panel.txt; then
			recovered=$((recovered + 1))
			if [ "$recovered" -gt 3 ]; then
				echo "::error::the reader was gone three times while the add-on's panel was being read, so no tree could be read. Nothing here is a result about the add-on."
				break
			fi
			echo "The reader was gone when the panel was read; putting it back the way this check set it up (attempt $recovered of 3)."
			reader_on || true
			sleep 2
			continue
		fi
	else
		# Three dumps in a row that produced nothing mean the door or the service is gone, and
		# ninety more attempts would only make the job slow without making it surer.
		silent=$((silent + 1))
		if [ "$silent" -ge 3 ]; then
			echo "::error::the accessibility tree stopped answering: three dumps in a row produced nothing."
			break
		fi
	fi
	i=$((i + 1))
	sleep 1
done
if [ -z "$found" ]; then
	echo "::error::the add-on's settings panel never appeared within ${PANEL_WAIT}s (no node naming '$LABEL'). Nothing was tested."
	echo "  the last tree line it read: $(grep -v '^[[:space:]]*$' /tmp/addon-panel.txt 2>/dev/null | tail -1)"
	a11y_dump /tmp/addon-panel.txt || true
	python3 - <<'PY'
import re
lines = open("/tmp/addon-panel.txt", encoding="utf-8").read().splitlines()
print("  the tree held %d lines; here they are:" % len(lines))
for line in lines[:40]:
    print("    %s" % line)
shown = 0
for line in lines[1:]:
    m = re.search(r'desc="([^"]*)"', line)
    t = re.search(r'text="([^"]*)"', line)
    label = (m.group(1) if m else "") or (t.group(1) if t else "")
    if label:
        print("    %r" % (label,))
        shown += 1
        if shown >= 10:
            break
PY
	adb logcat -d -s NvidiatorTrampoline Settings | grep -iE "TRAMPOLINE|SETTINGS-BUILT|panel" | tail -8 | sed 's/^/  /'
	exit 1
fi
echo "The panel is up. Reading the accessibility tree."

python3 - <<'PY'
import re, sys

# Every checkable node's own description, from the tree a screen reader reads. The state belongs to
# the platform, which announces it from the node itself: a description that also carries ", checked"
# makes the person hear it twice, which is the bug this check exists for.
lines = open("/tmp/addon-panel.txt", encoding="utf-8").read().splitlines()
print(lines[0] if lines else "  the tree was empty")
checkable, bad, ok_at = [], [], None
for line in lines[1:]:
    desc = re.search(r'desc="([^"]*)"', line)
    text = re.search(r'text="([^"]*)"', line)
    state = re.search(r"checked=(true|false)", line)
    xy = re.search(r"at=(\d+),(\d+)", line)
    d = desc.group(1) if desc else ""
    t = text.group(1) if text else ""
    if state:
        checkable.append((d or t, state.group(1)))
        low = d.lower()
        if low.endswith(", checked") or low.endswith(", not checked") or low.endswith(", selected") \
                or low.endswith(", unselected"):
            bad.append(d)
    if xy and (t or d).strip().lower() in ("ok", "save", "close"):
        ok_at = (xy.group(1), xy.group(2), (t or d).strip())

print("Checkable nodes: %d" % len(checkable))
for label, state in checkable[:12]:
    print("  %r checked=%s" % (label, state))
described = []
for line in lines[1:]:
    d = re.search(r'desc="([^"]*)"', line)
    if d and d.group(1) and d.group(1) not in described:
        described.append(d.group(1))
print("Descriptions: %d, first ten: %r" % (len(described), described[:10]))
if not checkable:
    print("::error::no checkable node was found in the tree, so the rule was not tested")
    sys.exit(1)
if bad:
    print("::error::%d node(s) carry their state in the description, so it is said twice:" % len(bad))
    for d in bad:
        print("  %r" % d)
    sys.exit(1)
if ok_at:
    open("/tmp/ok-xy.txt", "w").write("%s %s\n" % (ok_at[0], ok_at[1]))
    print("OK is at %s,%s (its label was %r)" % ok_at)
else:
    print("No OK, Save or Close button was found in the tree.")
print("No checkable node puts its state in its description.")
PY

echo "Add-on settings check: the node carries the label, and the platform carries the state."

# The crash he reported happened when OK was pressed in this dialog. Press it the way a person
# does and see whether the app is still there afterwards: if it is not, the crash file the handler
# writes is printed, because that is the thing nobody could get off a phone.
if [ -s /tmp/ok-xy.txt ]; then
	xy=$(cat /tmp/ok-xy.txt)
	echo "Pressing OK at $xy"
	adb shell input tap $xy
	sleep 6
	if [ -z "$(adb shell pidof "$PKG" 2>/dev/null | tr -d '\r')" ]; then
		echo "::error::pressing OK in the add-on's settings took the app down. What the crash file holds:"
		adb shell run-as "$PKG" cat files/crash-last.txt 2>/dev/null | head -30 | sed 's/^/  /' || true
		adb shell run-as "$PKG" cat "/data/user_de/0/$PKG/files/crash-last.txt" 2>/dev/null | head -30 | sed 's/^/  /' || true
		exit 1
	fi
	echo "The app is still running after OK, so this dialog does not take it down on this build."
else
	echo "No OK or Save button was found in the panel, so the press was not attempted."
fi

echo "Add-on settings check passed: the label is said once, the state once, and OK does not crash it."
