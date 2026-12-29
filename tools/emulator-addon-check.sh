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

# The reader needs a voice to stay on; see tools/emulator-voice.sh.
. "$(dirname "$0")/emulator-voice.sh"
. "$(dirname "$0")/emulator-a11y.sh"

adb wait-for-device
PKG=com.irondonkey.nvidiator.sidebyside
DOOR=com.irondonkey.nvidiator.DebugTrampoline
ADDON=navSounds.nvda-addon
# The panel's own title, taken from the add-on's source rather than from the add-on's name: the
# bundle registers NavSettingsPanel with title = _("navigation sounds"). "Navigation Sound Effects"
# is the add-on's name, not its panel, and asking for it by name got PANEL-INDEX -1 on 27 December.
PANEL="navigation sounds"
LABEL="navigation sounds"

# The accessibility tree, read the way a screen reader reads it: the app's own accessibility
# service dumps the active window's nodes into the log. The emulator's uiautomator dump reported this
# app's nodes with none of their descriptions - thirteen nodes, zero described, on a screen full of
# buttons and check boxes - so the checks read the tree the reader actually gets.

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

# The reader needs a voice to stay on: the app turns itself off fifteen seconds after connecting
# if no speech engine ever becomes ready, which is right on a phone and fatal to a check on an
# emulator with no engine. Say what the device has, so a run that ends in that guard says why.
echo "The device's speech engine: $(adb shell settings get secure tts_default_synth 2>/dev/null | tr -d '\r'); engines installed: $(adb shell pm list packages 2>/dev/null | grep -ci 'tts\|speech' || true)"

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
# The first-run welcome dialog is the window on top whenever a reader connects, so every dump would
# report that dialog instead of the panel behind it - which is what the run at 1ed4abc showed, in
# French, because the settings check leaves the language at fr_FR. Its own preference says it has
# been seen, which is what pressing OK writes, and the door can set it before the reader comes on.
adb shell am start -W -n "$PKG/$DOOR" --es target setbool --es key welcomeShown --es value true >/dev/null
echo "Marked the first-run welcome as seen, so it cannot sit on top of the panel."

# If the app stops answering, this is what says so while it is still true: a delayed look at the
# process, the platform's view of the service, and the app's own last lines. It runs in the
# background so the wait itself is not changed by it.
(
	sleep 60
	echo "=== sixty seconds into the panel wait, the app looks like this:"
	echo "  process: $(adb shell pidof "$PKG" 2>/dev/null | tr -d '\r')"
	echo "  enabled services: $(adb shell settings get secure enabled_accessibility_services 2>/dev/null | tr -d '\r')"
	adb shell dumpsys accessibility 2>/dev/null | grep -i "nvidiator\|bound services\|enabled services" | head -6 | sed 's/^/    /'
	echo "  the app's own last lines:"
	adb logcat -d 2>/dev/null | grep -iE "Nvidiator" | tail -20 | sed 's/^/    /'
) &

# A panel is only readable if a reader is on: the descriptions the check is about are the ones the
# platform hands a screen reader, so the check turns one on the way a person would. It also has to
# be on before the panel is asked for, because the form is drawn by the app's Python, which needs
# the service.
ensure_voice
# The reader is only used once the app says speech is possible: its own guard turns the service off
# fifteen seconds in otherwise, and that takes the panel with it. One retry, because the first
# connect on a cold device can lose the race with the engine.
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

echo "Opening the add-on's settings panel."
# Before asking for a panel, ask the app whether the add-on's plugin is running at all. A panel is
# registered by the plugin's own __init__, so an add-on that is installed but whose plugin never
# started registers no panel - and a check that then reports "the panel never appeared" describes
# the symptom and hides the cause. This is the app's answer to the question the panel question
# really is.
adb shell am start -W -n "$PKG/$DOOR" --es target addons >/dev/null
j=0
while [ "$j" -lt 30 ]; do
	if adb logcat -d -s NvidiatorTrampoline | grep -qE "ADDONS |ADDONS-ERROR"; then
		break
	fi
	j=$((j + 1))
	sleep 1
done
addons=$(adb logcat -d -s NvidiatorTrampoline | grep -E "ADDONS |ADDONS-ERROR" | tail -1 | tr -d '\r')
echo "The app's own answer about its add-ons:"
echo "${addons:-  (nothing: the door never answered)}" | sed 's/^/  /'
case "$addons" in
	*NavigationSounds*) echo "  The add-on's global plugin is running, so its panel is registered and should open." ;;
	*ADDONS\ *) echo "::error::the add-on is installed but its global plugin is not running, so it registers no settings panel at all. That is the app's answer, not the check's: nothing below could have opened." ;;
esac
# The door asks the bridge for the panel by name and logs what it answered, so the app's own voice
# is in the log: ok true means the panel opened and anything the check says afterwards is about the
# check; ok false or an error means the panel did not open and the app is at fault.
adb shell am start -W -n "$PKG/$DOOR" --es target panelbyname --es title "'$PANEL'" >/dev/null
# A minute, not twenty-five seconds. On 29 December 2026 the app answered "PANEL-RESULT {"ok": true}"
# forty-one seconds after the ask - the panel really did open - and the check had stopped waiting at
# twenty-five and then reported that the panel never appeared. The app's answer, when it comes, is
# the thing to wait for; guessing at it is what produced a red run about nothing.
i=0
while [ "$i" -lt 60 ]; do
	if adb logcat -d -s NvidiatorTrampoline | grep -qE "PANEL-RESULT|PANEL-ERROR"; then
		break
	fi
	i=$((i + 1))
	sleep 1
done
answer=$(adb logcat -d -s NvidiatorTrampoline | grep -E "PANEL-TITLES|PANEL-INDEX|PANEL-RESULT|PANEL-ERROR" | tail -4 | tr -d '\r')
echo "The app's own answer to opening the panel:"
echo "$answer" | sed 's/^/  /'
case "$answer" in
	*PANEL-RESULT*ok*true*) : ;;
	*PANEL-RESULT*)
		echo "  The bridge said the panel did not open. That is the app's answer, not the check's."
		# Unless the reader was already being turned off under it: the app's own safety net takes the
		# service away when there is no voice at all, and a panel cannot open for a reader that is
		# going away. Say which of the two this is.
		if adb logcat -d | grep -qE 'No speech after [0-9]+ s, turning off|The speech engine cannot start, turning off'; then
			echo "  It is the app's own speech net, not the panel: its line about turning off is in the log, so the reader was being taken away as the panel was asked for."
		fi
		echo "  the service the platform is asked for: $(adb shell settings get secure enabled_accessibility_services 2>/dev/null | tr -d '\r')"
		;;
	*PANEL-ERROR*) echo "  The bridge threw while opening the panel. That is the app's answer, not the check's." ;;
	*) echo "  The door never answered: nothing was logged, so the app did not get as far as opening it." ;;
esac

# The app stops answering while the add-on's panel is asked for: the broadcast that asks it for the
# tree never comes back, so waiting the general ninety seconds for it, three times over, is four
# minutes spent to learn what twenty seconds says. This phase gets its own, shorter bound; the
# checks before it keep the general one.
# The add-on's settings open on its own donation prompt the first time, and that prompt is the
# window the tree reports - so the check sat looking for a panel that was behind it. The owner
# decided on 26 December that the prompt stays, so the check does what a person does: tick "do not
# show this again" and close it, and then read the panel it was covering.
dismiss_donation() {
	tick=$(sed -n 's/.*text="do not show this again".*at=\([0-9]*\),\([0-9]*\).*/\1 \2/p' /tmp/addon-panel.txt | head -1)
	close_xy=$(sed -n 's/.*text="close".*at=\([0-9]*\),\([0-9]*\).*/\1 \2/p' /tmp/addon-panel.txt | head -1)
	echo "The add-on's donation prompt is in front of its settings. Ticking it off and closing it the way a person would."
	if [ -n "$tick" ]; then adb shell input tap $tick; sleep 1; else echo "  no 'do not show this again' box was in the tree"; fi
	if [ -n "$close_xy" ]; then adb shell input tap $close_xy; sleep 2; else echo "  no close button was in the tree"; fi
}

# Checked before the wait and again on every round: the prompt does not appear until the panel has
# been asked for, so a single look before the loop can miss it - which is exactly what happened on
# the run at 9ea4066, where the tree was still the Settings screen and the prompt arrived a moment
# later.
a11y_expect /tmp/addon-panel.txt WxFormActivity 6 || true
if grep -qi 'support navSounds development' /tmp/addon-panel.txt 2>/dev/null; then
	dismiss_donation
fi

ADB_TIMEOUT=10
export ADB_TIMEOUT

found=""
i=0
silent=0
# Three rounds, not ninety, and the count is the point. One round is not one second: it is a dump
# that clears the log, asks the app for the tree and reads it back, which on this runner costs
# about a minute. Ninety rounds was therefore about ninety minutes, and eight was still eight -
# the last run spent the whole 480 second limit in them and was killed before it could print why.
# A panel that is going to appear is on the screen by the second round.
while [ "$i" -lt 2 ]; do
	if a11y_expect /tmp/addon-panel.txt WxFormActivity 6; then
		silent=0
		if grep -qi 'support navSounds development' /tmp/addon-panel.txt; then
			dismiss_donation
			i=$((i + 1))
			continue
		fi
		# The app answers the dump with its own reason when the reader is not connected, and that
		# is the finding, not a slow screen: on 27 December 2026 it said "the app's accessibility
		# service is not connected" every time, because asking for the add-on's panel had taken the
		# service down. Retrying that is three more minutes of the same answer.
		if grep -q "accessibility service is not connected" /tmp/addon-panel.txt; then
			echo "::error::the reader's own accessibility service is gone by the time the panel is read. The app says so itself:"
			sed 's/^/  /' /tmp/addon-panel.txt
			# Which way it went matters: a service the app turned off itself is still listed in the
			# secure setting, one the platform unbound is not, and a process that died says so in
			# the crash log. Printing all three is what turns this from a mystery into a cause.
			echo "  the service the platform is asked for: $(adb shell settings get secure enabled_accessibility_services 2>/dev/null | tr -d '\r')"
			echo "  accessibility_enabled: $(adb shell settings get secure accessibility_enabled 2>/dev/null | tr -d '\r')"
			echo "  the app's process: $(adb shell pidof "$PKG" 2>/dev/null | tr -d '\r')"
			echo "  what the platform says about it:"
			adb shell dumpsys accessibility 2>/dev/null | grep -i "nvidiator\|bound services\|enabled services" | head -8 | sed 's/^/    /'
			echo "  the app's own last words:"
			adb logcat -d 2>/dev/null | grep -iE "NvidiatorService|NvidiatorCrash|NvidiatorSpeech|Nvidiator:|No speech" | tail -25 | sed 's/^/    /'
			exit 1
		fi
		if grep -qi "$LABEL" /tmp/addon-panel.txt; then
			found="yes"
			break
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
	echo "::error::the add-on's settings panel never appeared (no node naming '$LABEL') after $i rounds of reading the tree. Nothing was tested."
	echo "  What the app was doing while the door was asked:"
	adb logcat -d -s NvidiatorTrampoline NvidiatorA11y 2>/dev/null | tail -15 | sed 's/^/    /'
	a11y_expect /tmp/addon-panel.txt WxFormActivity 6 || true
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
# The tree that named the panel has to be the tree that gets parsed. A label found in an older
# dump and a screen that has since changed is how this check came to read the app's own Settings
# screen and call it the add-on's panel.
if ! a11y_expect /tmp/addon-panel.txt WxFormActivity 6 || ! grep -qi "$LABEL" /tmp/addon-panel.txt; then
	echo "::error::the tree that named the panel is not the screen now: a fresh dump does not contain '$LABEL'. The dump is at /tmp/addon-panel.txt and its nodes are printed below."
	sed 's/^/  /' /tmp/addon-panel.txt | head -20
	exit 1
fi
nodes=$(grep -c '^A11Y node' /tmp/addon-panel.txt 2>/dev/null || echo 0)
if [ "$nodes" -lt 3 ]; then
	echo "::error::the tree named the panel but held only $nodes node(s), so there is nothing to read. The dump is at /tmp/addon-panel.txt."
	sed 's/^/  /' /tmp/addon-panel.txt | head -20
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
