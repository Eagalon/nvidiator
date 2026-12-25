"""The About screen's addresses, and the way it opens them.

Run with Python 3:  python3 tests/test_about.py

The About screen is the one place the app points at itself: the release page, the Telegram channel
the announcements go to, and the source. The person reading it is using a screen reader, so a wrong
address is not something they can catch by looking at it - a mistyped handle sends them to a
stranger's channel and nothing on the way says so, and a link that opens nothing is a tap that did
nothing. That is why the addresses live in one class rather than as literals in the screen, and why
this test pins them: the exact release page under this repository, the exact channel handle, and
https on a host the app means.

The behaviour itself needs a phone: that a tap opens the browser, that the address is spoken before
it leaves, and that the copy fallback appears when nothing answers. What is checked here is the
shape of the fix and the addresses themselves.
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


def read(path):
	# A file that does not exist yet reads as empty, so an old tree fails the checks below
	# instead of stopping at the first missing file.
	if not os.path.exists(path):
		return ""
	with open(path, encoding="utf-8") as f:
		return f.read()


links = read(os.path.join(JAVA, "AboutLinks.java"))
about = read(os.path.join(JAVA, "AboutActivity.java"))
strings = read(STRINGS)

# --- the addresses, exactly -------------------------------------------------------------------
check("the release page is this repository's",
      'RELEASES = "https://github.com/Eagalon/nvidiator/releases"' in links, True)
check("the Telegram channel is the one he named",
      'TELEGRAM = "https://t.me/nvidiator"' in links, True)
check("the source is this repository",
      'SOURCE = "https://github.com/Eagalon/nvidiator"' in links, True)

found = re.findall(r'"(https?://[^"]+)"', links)
check("the class holds three addresses and no others", len(found), 3)
check("every one of them is https", [u for u in found if not u.startswith("https://")], [])
check("no address is plain http", "http://" in links, False)
check("the hosts are the two the app means",
      sorted({u.split("/")[2] for u in found}), ["github.com", "t.me"])

# The host rule is what refuses a lookalike: the test for it is in tests/java, next to the class.

# --- the screen shows them, and names them from the strings file --------------------------------
for constant, label_id in (("RELEASES", "about_open_releases"),
                           ("TELEGRAM", "about_open_telegram"),
                           ("SOURCE", "about_open_source")):
	check("the About screen has a button for " + constant, "AboutLinks." + constant in about, True)
	check("its label is a string, not English in the Java", 'name="' + label_id + '"' in strings, True)
	check("and the screen reads it from there", "R.string." + label_id in about, True)

check("the address is spoken in the button's description",
      "setContentDescription(label + \", \" + url)" in about, True)

# --- opening one says where it is going, and a link that opens nothing says so ------------------
check("the address is spoken before the app is left", "R.string.about_link_opening" in about, True)
check("a phone with nothing to open it says so", "R.string.about_link_failed" in about, True)
check("and offers the address to copy", "R.string.about_link_copy" in about, True)
check("a constant this app got wrong is refused, not opened",
      "AboutLinks.openable(url)" in about, True)
check("the screen speaks through the reader, not its own TTS", "Ui.speak(" in about, True)

# --- the rest of what an About screen has to say ------------------------------------------------
check("the channel's cost is stated here", "R.string.about_channel_switch" in about, True)
check("and it is the per-channel keys, in so many words",
      "own signing key" in strings, True)
check("What's new is reachable from here", 'UiText.get(this, "menuWhatsNew")' in about, True)
check("so is the licence", 'UiText.get(this, "menuLicense")' in about, True)
check("and the update check", "UpdateActivity.class" in about, True)
check("the About screen still names the source in its text",
      "Source: https://github.com/Eagalon/nvidiator" in strings, True)
check("and still says it is unofficial", "not affiliated with or endorsed by NV Access" in strings, True)

# --- the class is on the JVM test run, or the host rule is untested -----------------------------
runner = read(os.path.join(HERE, "java", "run.sh"))
check("AboutLinks is compiled by the JVM tests", "AboutLinks.java" in runner, True)
check("and its rule is checked there", "aboutLinks()" in read(
	os.path.join(HERE, "java", "com", "irondonkey", "nvidiator", "DecisionTests.java")), True)

print("%d failed" % fails)
sys.exit(1 if fails else 0)
