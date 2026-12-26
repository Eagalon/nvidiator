"""Input gestures: grouped commands, per-command reset, visible conflicts, and rebindable keys.

Run with Python 3:  python3 tests/test_gestures.py

Four things were missing from the gestures screen: a command could not be reset on its own, a
gesture that already ran something could be taken over without a word, the keyboard commands were
fixed while touch gestures were rebindable, and sixty-odd commands came in one flat list.

This checks the shape of all four, plus the two rules that must survive: a gesture the phone
cannot send is never offered, and the NVDA menu always keeps a way in, now across touch gestures
and keys together. The rules themselves (reset in both directions, conflict arithmetic, the menu
check) are covered on a plain JVM by tests/java.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
JAVA = os.path.join(ROOT, "src", "main", "java", "com", "irondonkey", "nvidiator")
STRINGS = os.path.join(ROOT, "src", "main", "res", "values", "strings.xml")

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


def read(name):
	path = os.path.join(JAVA, name)
	if not os.path.exists(path):
		return ""
	return open(path, encoding="utf-8").read()


gestures = read("GestureMap.java")
keymap = read("KeyMap.java")
service = read("NvidiatorService.java")
activity = read("InputGesturesActivity.java")
prefs = read("Prefs.java")
strings = open(STRINGS, encoding="utf-8").read()

# 1. Reset: one command, and everything.
check("a command can be reset on its own", "public static void resetCommand(Map<String, String> overrides, String command)" in gestures, True)
check("the screen offers it per command", "GestureMap.resetCommand(overrides, command)" in activity, True)
check("a key command can be reset on its own", "public static void resetCommand(Map<String, String> overrides, String command, Map<String, String> defaults)" in keymap, True)
check("the screen resets a command's keys too", "KeyMap.resetCommand(keyOverrides, command, keyDefaults)" in activity, True)
check("reset all clears touch gestures", "overrides.clear();" in activity, True)
check("reset all clears keys as well", "keyOverrides.clear();" in activity, True)

# 2. Conflicts: named before they take effect, and the loser stays visible.
check("a conflict is described, not silent", "gest_cmd_conflict" in activity, True)
check("the message names the gesture, the command it runs and the command taking it",
      strings.count('%1$s already runs %2$s. Give it to %3$s instead?'), 1)
check("the change only happens when the user takes it",
      "setPositiveButton(getString(R.string.gest_cmd_assign), (d, w) -> take.run())" in activity, True)
check("and cancelling changes nothing", activity.count('setNegativeButton(t("cancel"), null)') >= 4, True)
check("an unbound command is shown, not hidden", "gest_cmd_unbound" in activity, True)
check("and it is a real string", '<string name="gest_cmd_unbound">' in strings, True)

# 3. Keyboard: rebindable through the same screen and the same rules.
check("KeyMap exists", "public final class KeyMap" in keymap, True)
check("the keyboard has its own stored changes", 'KEY_MAP = "keyMap"' in prefs, True)
check("the service applies them when a key arrives",
      "KeyMap.resolve(id, nvdaKeyCommand(" in service, True)
check("the service offers its key layout to the screen", "keyboardGesturesJson()" in service, True)
check("the screen offers adding a key", "gest_cmd_add_key" in activity, True)
check("keys get the same conflict check", "assignKey(" in activity and "gest_cmd_conflict" in activity, True)
check("the menu rule looks at keys and touch together",
      "KeyMap.menuReachable(overrides, keyDefaults, keyOverrides)" in activity, True)
check("and KeyMap implements it across both", "GestureMap.hasBinding(\"menu\", touchOverrides) || hasBinding(\"menu\", keyDefaults, keyOverrides)" in keymap, True)

# 4. Grouping: by what a command does, for navigation only.
check("GestureMap knows the groups", "public static final String[] GROUPS" in gestures, True)
check("every command maps to one", "public static String groupOf(String command)" in gestures, True)
check("the screen walks the groups", "for (String group : GestureMap.GROUPS)" in activity, True)
check("each group gets a heading", "Ui.heading(this, list, groupLabel(group), 20)" in activity, True)
# fill() builds the list from groups; GESTURES is only walked when picking one to give away.
if "private void fill()" in activity:
	fill_body = activity[activity.index("private void fill()"):]
	if "private void addonSection()" in fill_body:
		fill_body = fill_body[:fill_body.index("private void addonSection()")]
else:
	fill_body = activity
check("the list is built from groups, not from one flat gesture list", "GestureMap.GESTURES" in fill_body, False)

# The two rules that must survive.
check("a gesture this phone cannot send is never offered", "if (!GestureMap.available(g[0])) continue;" in activity, True)
check("the menu cannot be left with no way in", "sayMenuRequired()" in activity, True)
check("and that check runs after every change", activity.count("if (!menuReachable())"), 4)

# 5. "No next X" names what it could not find. A form field is not one of NVDA's roles, so it has
# words of its own; before, it fell through to the role name "unknown" and the reader said
# "No next unknown" to someone looking for a text box.
service = read("NvidiatorService.java")
strings_xml = open(STRINGS, encoding="utf-8").read()
check("a form field has words of its own", "R.string.qn_form_field" in service, True)
check("and the words are in the strings file", 'name="qn_form_field"' in strings_xml, True)
check("no single-letter kind falls through to unknown", 'default: return "UNKNOWN";' in service, False)

# 6. Add-on commands can be given a gesture from this screen, not only from the Add-ons screen.
# NVIDIATOR-16: the Input gestures rework left the add-on section as plain text, so a person who
# had always assigned add-on commands here found the capability gone. The picker lives in one
# place now, so both screens offer the same gestures and neither can quietly lose it again.
picker = read("AddonGesturePicker.java")
check("the add-on section lists the add-on commands", "Addons.scriptList()" in activity, True)
check("each add-on command is tappable", "AddonGesturePicker.pick(this, r[0], r[1], r[2], this::fill)" in activity, True)
check("the add-on section is not plain text", "listed for reference" in activity, False)
check("the Add-ons screen uses the same picker", "AddonGesturePicker.pick(" in read("AddonScriptsActivity.java"), True)
check("the picker refuses to offer the menu gesture", '"menu".equals(cmd)) continue' in picker, True)
check("and it says so in words", 'name="gesture_addon_assign_hint"' in strings_xml, True)

# 7. The tutorial and the quick reference must teach the gesture that really runs the command.
# Three of them did not (NVIDIATOR-16 follow-up): swipe up then down was called the mode switch
# when it opens the actions menu, three-finger swipe down was called say all when it scrolls, and
# "Nvidiator+L twice spells" named a key that binds nothing. The claims are checked against
# GestureMap.DEFAULTS itself, so a line cannot drift away from the binding again.
defaults = dict(re.findall(r'DEFAULTS\.put\("([^"]+)", "([^"]+)"\)', gestures))
claimed = [
	("swipeUpDown", "nodeActions", "swipe up then down opens the actions menu"),
	("3fingerDoubleTap", "touchMode", "three-finger double tap switches mode"),
	("swipeDownUp", "sayAll", "swipe down then up is say all"),
	("3fingerSwipeDown", "scrollForward", "three-finger swipe down scrolls forward"),
	("3fingerSwipeUp", "scrollBackward", "three-finger swipe up scrolls back"),
	("swipeDownRight", "menu", "swipe down then right opens the menu"),
	("swipeDownLeft", "back", "swipe down then left is Back"),
]
for key, want, label in claimed:
	check(label, defaults.get(key), want)
check("the tutorial does not call swipe up then down the mode switch",
	"swipe up then down to switch" in strings_xml, False)
check("the tutorial names three-finger double tap for the mode switch",
	"double tap with three fingers to switch between object mode and text mode" in strings_xml, True)
check("the quick reference does not call swipe up then down the mode switch",
	"Swipe up then down, or three-finger double tap" in strings_xml, False)
check("the quick reference does not call three-finger swipe down say all",
	"Three-finger swipe down, or swipe down then up" in strings_xml, False)
check("the quick reference does not call three-finger swipe up report focus",
	"Three-finger swipe up: report focus" in strings_xml, False)
service_java = read("NvidiatorService.java")
key_method = service_java[service_java.index("private String nvdaKeyCommand"):]
key_method = key_method[:key_method.index("\n    private ")]
check("the spell command has no key of its own", '"spell"' in key_method, False)
check("and the quick reference no longer says it does",
	"Nvidiator+L twice: spell" in strings_xml, False)

# 7. Every command is described from strings.xml, so Input help and Input gestures can be
# translated with the rest. Three commands were described by English written into the Java: the
# Actions menu, and the two system bars.
puts = len(re.findall(r'commands\.put\("', service_java))
from_strings = len(re.findall(
	'commands\\.put\\("[^"]+", new Cmd\\(getString\\(R\\.string\\.\\w+\\),', service_java))
check("every command's description comes from the strings file", from_strings, puts)
for key in ("cmd_node_actions", "cmd_focus_nav_bar", "cmd_focus_status_bar"):
	check("the words for " + key + " are in the strings file", 'name="' + key + '"' in strings_xml, True)
check("and no command description is English written into the Java",
	'new Cmd("Actions menu' in service_java or 'new Cmd("Focus ' in service_java, False)

print("%d failed" % fails)
sys.exit(1 if fails else 0)
