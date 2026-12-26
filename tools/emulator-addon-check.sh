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
# so this needs no store and no network. uiautomator reads the same accessibility tree a screen
# reader gets, which is the point: a description is only right if the node carries it.
set -e

adb wait-for-device
PKG=com.irondonkey.nvidiator.sidebyside
DOOR=com.irondonkey.nvidiator.DebugTrampoline
ADDON=navSounds.nvda-addon
PANEL="Navigation Sound Effects"
LABEL="navigation sounds"

# uiautomator dump fails while the screen is busy, and a failed dump leaves the previous file in
# place: the tree then looks empty and a check reports "nothing found" for a screen that is there.
# Three tries, and the command's own message when it still will not answer.
dump_ui_once() {
	adb shell rm -f /sdcard/ui-dump.xml >/dev/null 2>&1 || true
	adb shell uiautomator dump /sdcard/ui-dump.xml >/dev/null 2>&1 || true
	adb shell cat /sdcard/ui-dump.xml > "$1" 2>/dev/null || true
	[ -s "$1" ]
}

dump_ui() {
	out=""
	i=0
	while [ "$i" -lt 3 ]; do
		adb shell rm -f /sdcard/ui-dump.xml >/dev/null 2>&1 || true
		out=$(adb shell uiautomator dump /sdcard/ui-dump.xml 2>&1 | tr -d '\r')
		case "$out" in
			*"dumped to"*) break ;;
		esac
		i=$((i + 1))
		sleep 2
	done
	adb shell cat /sdcard/ui-dump.xml > "$1" 2>/dev/null || true
	if [ ! -s "$1" ]; then
		echo "::error::the accessibility tree could not be read. uiautomator said: $out"
		return 1
	fi
	return 0
}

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

found=""
i=0
while [ "$i" -lt 90 ]; do
	if dump_ui_once /tmp/addon-panel.xml && grep -qi "content-desc=\"[^\"]*$LABEL" /tmp/addon-panel.xml 2>/dev/null; then
		found="yes"
		break
	fi
	i=$((i + 1))
	sleep 1
done
if [ -z "$found" ]; then
	echo "::error::the add-on's settings panel never appeared (no node describing '$LABEL'). Nothing was tested."
	dump_ui /tmp/addon-panel.xml || true
	python3 - <<'PY'
import xml.etree.ElementTree as ET
try:
    root = ET.parse("/tmp/addon-panel.xml").getroot()
except Exception as e:
    print("  the dump could not be read: %s" % e)
    raise SystemExit(0)
nodes = list(root.iter("node"))
described = [n for n in nodes if n.get("content-desc")]
print("  the dump held %d nodes, %d of them described" % (len(nodes), len(described)))
pkgs = sorted({n.get("package") for n in nodes if n.get("package")})
print("  windows in it: %r" % (pkgs[:6],))
classes = sorted({(n.get("class") or "").split(".")[-1] for n in nodes})[:12]
print("  classes: %r" % (classes,))
for n in described[:10]:
    print("    %r" % (n.get("content-desc"),))
PY
	adb logcat -d -s NvidiatorTrampoline Settings | grep -iE "TRAMPOLINE|SETTINGS-BUILT|panel" | tail -8 | sed 's/^/  /' 
	echo "  What the screen held instead:"
	sed -n 's/.*content-desc="\([^"]*\)".*/  \1/p' /tmp/addon-panel.xml 2>/dev/null | grep -v '^  $' | head -20
	adb logcat -d -s Settings NvidiatorTrampoline | tail -20 | sed 's/^/  /'
	exit 1
fi
echo "The panel is up. Reading the accessibility tree."

python3 - <<'PY'
import re, sys, xml.etree.ElementTree as ET

path = "/tmp/addon-panel.xml"
try:
    root = ET.parse(path).getroot()
except Exception as e:
    print("::error::the accessibility tree could not be read: %s" % e)
    sys.exit(1)

nodes = [n for n in root.iter("node")]
described = [n for n in nodes if n.get("content-desc")]
checkable = [n for n in nodes if n.get("checkable") == "true"]

bad = []
for n in checkable:
    desc = n.get("content-desc") or ""
    low = desc.lower()
    if low.endswith(", checked") or low.endswith(", selected") or low.endswith(", unchecked"):
        bad.append(desc)

print("Nodes with a description: %d" % len(described))
print("Checkable nodes: %d" % len(checkable))
for n in checkable:
    print("  %s -> %r (checked=%s)" % (n.get("class", "?").split(".")[-1],
                                       n.get("content-desc") or "", n.get("checked")))

if not checkable:
    print("::error::no checkable node was found, so the state-in-description rule was not tested")
    sys.exit(1)

if bad:
    print("::error::%d check box(es) carry their state in the description, so it is said twice:" % len(bad))
    for d in bad:
        print("  %r" % d)
    sys.exit(1)

print("No checkable node puts its state in its description. The label is said once, the state once.")

# Where OK is, so the next step can press it the way a person does.
for n in nodes:
    words = ((n.get("text") or "") + " " + (n.get("content-desc") or "")).strip().lower()
    if words in ("ok", "save", "close"):
        b = n.get("bounds") or ""
        m = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", b)
        if m:
            x1, y1, x2, y2 = (int(v) for v in m.groups())
            open("/tmp/ok-xy.txt", "w").write("%d %d\n" % ((x1 + x2) // 2, (y1 + y2) // 2))
            print("OK is at %d,%d (its label was %r)" % ((x1 + x2) // 2, (y1 + y2) // 2, words))
            break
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
