"""The app's own words live in strings.xml, not in the Java.

Run with Python 3:  python3 tests/test_own_strings.py

The interface has one place for its own English: src/main/res/values/strings.xml. Four things had
been written into the Java instead, so they could not be translated with the rest: the usage-hints
setting, the store's "add-ons inside the app" button and its "Help" button, and the percentage a
slider drag speaks while a translated one already existed beside it.

This checks that the words are in the file, that the screens use them from there, and that the
English text is no longer in the code, so a later edit cannot quietly put it back.
"""
import os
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
	with open(os.path.join(JAVA, name), encoding="utf-8") as f:
		return f.read()


strings = open(STRINGS, encoding="utf-8").read()

check("the settings label is a string", 'name="set_usage_hints"' in strings, True)
check("the store's bundled-add-ons button is a string", 'name="addon_bundled"' in strings, True)
check("the store's help button is a string", 'name="addon_help"' in strings, True)

settings = read("SettingsActivity.java")
check("the settings screen uses its string", "R.string.set_usage_hints" in settings, True)
check("and the English text is gone from it", "Report usage hints" in settings, False)

store = read("AddonStoreActivity.java")
check("the store uses its two strings",
      "R.string.addon_bundled" in store and "R.string.addon_help" in store, True)
check("and the English label is gone from it", "Add-ons inside the app" in store, False)
check("nor is there a bare Help button left", 'Ui.button(this, list, "Help"' in store, False)

# The online store's external download button: its label, the description beside it and the sentence
# it speaks were English written into the Java, on a screen whose other words are all strings.
online = read("OnlineAddonsActivity.java")
check("the store's download-site button is a string", 'name="online_download_site"' in strings, True)
check("and the sentence it speaks is one too", 'name="online_opening_site"' in strings, True)
check("the online store uses both",
      "R.string.online_download_site" in online and "R.string.online_opening_site" in online, True)
check("and the English label is gone from it", "Download from official site" in online, False)
check("nor is the sentence left in the code", "Opening official download page for " in online, False)

service = read("NvidiatorService.java")
check("the slider's percentage comes from the strings file",
      "R.string.slider_percent_fmt, pct" in service, True)
check("the words around it are strings too",
      "R.string.slider_set_fmt" in service
      and "R.string.slider_at_top" in service and "R.string.slider_at_bottom" in service, True)
check("no hardcoded percentage is left", 'pct + " percent"' in service, False)
check("nor a hardcoded set-to prefix", '"Set to " + t' in service, False)
check("nor hardcoded end-of-slider messages",
      '"Already at the top"' in service or '"Already at the bottom"' in service, False)

# --- what a brand-new user reads -----------------------------------------------------------------
# The accessibility confirmation dialog (service_description) is the first text a new user meets.
# Three strings called NVDA's sounds and wording Nvidiator's, because UiText.brand() rewrites NVDA
# to Nvidiator in everything it reads; these three are about NVDA itself, so they are exempt.
ui_text = read("UiText.java")
main = read("MainActivity.java")
check("the accessibility summary keeps NVDA's name",
      "Unofficial screen reader with NVDA\\'s sounds" in strings, True)
check("the accessibility description keeps it too",
      "brings NVDA\\'s sounds, wording, translations" in strings, True)
check("so does the main screen's introduction",
      "An unofficial port of NVDA\\'s sound and soul" in strings, True)
for key in ("service_summary", "service_description", "main_intro"):
	check("brand() leaves " + key + " alone", '"' + key + '"' in ui_text, True)
check("About names this repository as the source",
      "Source: https://github.com/Eagalon/nvidiator" in strings, True)
check("and not the old upstream address", "m83384682-coder" in strings, False)
check("the changelog waits for an update, not a first install",
      "if (previous.isEmpty() || previous.equals(current)) return;" in main, True)

# --- a check box says its state once -------------------------------------------------------------
# Every toggle on the Settings screen used to put its state into its own description as well
# ("Play sounds, checked"), and the check box's state is what speaks it: the reader said "Play
# sounds, checked, check box, checked", and TalkBack reads the description and then the state in the
# same order. The description is the label alone; the state comes from the widget.
check("the settings check box describes its label, not its state",
      "cb.setContentDescription(label);" in settings, True)

# The rule reads every file that writes a content description, not one screen. It used to read only
# SettingsActivity, which is why it stayed green while the screen the person actually hit - an
# add-on's settings dialog - went on saying every state twice.
import re
state_words = ('", checked"', '", not checked"', '", selected"', '", unselected"')
offenders = []
for name in sorted(os.listdir(JAVA)):
	if not name.endswith(".java"):
		continue
	text = read(name)
	for call in re.finditer(r"setContentDescription\((?:[^;]|\)\s*;)*?\);", text):
		for word in state_words:
			if word in call.group(0):
				offenders.append(name + ": " + word)
				break
check("no screen writes a widget's state into its description", offenders, [])


# --- the words that were still written into the Java ---------------------------------------------
# The checks above are per string: each was found by hand, one screen at a time. This is the same
# rule as a scan, so the next one is caught instead of found. It reads every call that puts text in
# front of a person - a spoken line, a dialog button, a hint, a label - and wants a string resource
# or a catalogue key there, never English written into the Java.
online = read("OnlineAddonsActivity.java")
check("the update prompt's choices are strings",
      'name="update_now"' in strings and 'name="update_later"' in strings
      and 'name="update_never_version"' in strings and 'name="update_never_always_fmt"' in strings, True)
check("and the prompt uses them",
      "R.string.update_now" in online and "R.string.update_never_always_fmt, name" in online, True)
check("its title is a string too", "R.string.update_title_fmt, name" in online, True)
check("the words it says back are strings",
      "R.string.update_later_said" in online and "R.string.update_never_said_fmt, name" in online
      and "R.string.update_never_version_said_fmt, name" in online, True)
check("and so is the downloading sentence", "R.string.downloading_fmt, label" in online, True)
check("none of the English is left in the update prompt",
      '"Okay, later."' in online or '". Please wait."' in online or '"Update now"' in online, False)

settings = read("SettingsActivity.java")
check("the speech dictionary's labels are strings",
      "R.string.dict_word_hint" in settings and "R.string.dict_replacement_hint" in settings
      and "R.string.dict_whole_words" in settings, True)
check("its buttons are too",
      "R.string.dialog_add" in settings and "R.string.dialog_cancel" in settings
      and "R.string.dialog_close" in settings, True)
check("and what it says back after adding a word",
      "R.string.dict_added" in settings and "R.string.dict_add_failed" in settings, True)
check("a saved word is read from one format, not glued together",
      "R.string.dict_row_fmt" in settings and '" is said as "' in settings, False)
check("none of the dictionary's English is left in the code",
      "Word to replace" in settings or "Say this instead" in settings or "Only whole words" in settings, False)
check("the Voice chooser's label is a string",
      "R.string.settings_voice" in settings and '"Voice"' in settings, False)

WORDY = re.compile(r'\b(?:say|speak|toast|setTitle|setText|setHint|setMessage|setSummary'
                   r'|setContentDescription|setPositiveButton|setNegativeButton|setNeutralButton'
                   r'|Ui\.text|Ui\.button|Ui\.link)\s*\(\s*"([^"]{2,})"')
ARRAY = re.compile(r'String\[\]\s+\w+\s*=\s*\{[^}]*\}')
# Named, with the reason: a crash log's own text file, and two audio stream labels handed to the
# platform, none of which a person reads or hears as the app's words.
ALLOWED = {
	("CrashLog.java", "(not available)\\n"),
	("NvidiatorService.java", "Nvidiator / Accessibility"),
	("NvidiatorService.java", "Voice Call"),
}
wordy = []
for name in sorted(os.listdir(JAVA)):
	if not name.endswith(".java"):
		continue
	for i, line in enumerate(read(name).splitlines(), 1):
		for m in WORDY.finditer(line):
			text = m.group(1)
			if re.search(r"[A-Za-z]", text) and (name, text) not in ALLOWED:
				wordy.append("%s:%d %s" % (name, i, text))
		if ARRAY.search(line):
			for text in re.findall(r'"([^"]{2,})"', line):
				if re.search(r"[A-Za-z]", text) and " " in text and (name, text) not in ALLOWED:
					wordy.append("%s:%d %s" % (name, i, text))
check("no screen is handed English where a string belongs", wordy, [])

# The list handed to a translator is only useful if it is the whole list and nothing else, so it is
# checked against the strings file rather than trusted.
tsv_path = os.path.join(ROOT, "docs", "translation", "strings-en.tsv")
listed = []
if os.path.exists(tsv_path):
	with open(tsv_path, encoding="utf-8") as fh:
		for line in fh:
			if line.startswith("#") or not line.strip():
				continue
			listed.append(line.split("\t")[0])
in_strings = re.findall(r'<string name="([^"]+)"', strings)
check("the translator list exists", os.path.exists(tsv_path), True)
check("it lists every string the app has", sorted(set(in_strings) - set(listed)), [])
check("and nothing the app does not have", sorted(set(listed) - set(in_strings)), [])

print("%d failed" % fails)
sys.exit(1 if fails else 0)
