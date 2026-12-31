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
# rule as a scan, so the next one is caught instead of found.
#
# It reads the activities - the files that build a screen - and looks for English in two places: a
# literal handed straight to something that shows or says text, and a literal built into a name that
# such a call shows later in the same file. Both shapes were live when this was written: the add-on
# removal error was the second one, and a scan that only knew the first passed it.
#
# What it does not cover, said plainly so it is not read as more than it is. The reader's own speech
# (NvidiatorService, Speech, the bridge) is NVDA's vocabulary and a separate migration, so it is not
# scanned here. A literal held in a field, returned from another class, or read from a bundle is
# invisible to this. A word that is not English passes it.
SINKS = ("say(", "speak(", "toast(", "error(", "Ui.text(", "Ui.heading(", "Ui.link(", "Ui.button(",
         "Ui.page(", "setTitle(", "setText(", "setMessage(", "setSummary(", "setHint(",
         "setContentDescription(", "setPositiveButton(", "setNegativeButton(", "setNeutralButton(",
         "value(")
LITERAL = re.compile(r'"((?:[^"\\]|\\.)*)"')
ASSIGN = re.compile(r'^\s*(?:final\s+)?String\s+(\w+)\s*=\s*(.+);\s*$')
# Named, with the reason: a crash log's own text file, which a person reads in a text viewer, not
# on a screen the app builds.
ALLOWED = {("CrashLog.java", "(not available)\\n")}


def words_in(code):
	found = []
	for raw in LITERAL.findall(code):
		if " " in raw and re.search(r"[A-Za-z]", raw):
			found.append(raw)
	return found


offenders = []
for name in sorted(os.listdir(JAVA)):
	if not name.endswith("Activity.java"):
		continue
	lines = read(name).splitlines()
	assigned = {}
	for i, line in enumerate(lines, 1):
		code = line.split("//")[0]
		if not code.strip() or "Log." in code:
			continue
		from_text = re.search(r"\bt\(|UiText\.get|getString\(", code) is not None
		if any(k in code for k in SINKS) and not from_text:
			for text in words_in(code):
				if (name, text) not in ALLOWED:
					offenders.append("%s:%d %s" % (name, i, text))
		m = ASSIGN.match(code)
		if m and "getString(" not in m.group(2) and not re.search(r"\bt\(", m.group(2)):
			found = words_in(m.group(2))
			if found:
				assigned.setdefault(m.group(1), []).extend((i, text) for text in found)
	for var, items in assigned.items():
		used = re.compile(r"\b" + re.escape(var) + r"\b")
		for line in lines:
			code = line.split("//")[0]
			if any(k in code for k in SINKS) and used.search(code):
				for line_no, text in items:
					if (name, text) not in ALLOWED:
						offenders.append("%s:%d %s" % (name, line_no, text))
check("no activity is handed English where a string belongs", sorted(set(offenders)), [])

# The list handed to a translator is only useful if it is the whole list, nothing else, and the same
# words the app shows, so it is generated from strings.xml and compared against what is on disk.
tsv_path = os.path.join(ROOT, "docs", "translation", "strings-en.tsv")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import make_translator_list as translator
wanted = translator.rows(strings)
listed = translator.read_rows(tsv_path)
check("the translator list exists", os.path.exists(tsv_path), True)
check("it lists every string the app has", sorted(set(n for n, _ in wanted) - set(n for n, _ in listed)), [])
check("and nothing the app does not have", sorted(set(n for n, _ in listed) - set(n for n, _ in wanted)), [])
check("and says what the app says, paragraph breaks included",
      sorted((n, v) for n, v in wanted if dict(listed).get(n) != v), [])

print("%d failed" % fails)
sys.exit(1 if fails else 0)
