"""Every add-on the in-app library offers must be a bundle that actually ships.

Run with Python 3:  python3 tests/test_library_assets.py

The library dialog in AddonStoreActivity lists whatever library.json holds, and both install
buttons open each listed file from assets/addonLibrary. Three entries used to have no file
behind them (navSounds, phoneticPunctuation, clock), so the dialog offered 23 add-ons, only 20
could install, and "Install all" finished with "3 add-on(s) could not be installed" every time.
For a screen reader user that is indistinguishable from a real install failure.

This checks the two lists agree in both directions, so an entry cannot be added without its
bundle or a bundle added without an entry. It needs no device and no add-ons loaded: it reads
the directory and the JSON.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "..", "src", "main", "assets", "addonLibrary")

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


with open(os.path.join(LIB, "library.json"), encoding="utf-8") as f:
	entries = json.load(f)
bundles = sorted(n for n in os.listdir(LIB) if n.endswith(".nvda-addon"))
listed = [e.get("file", "") for e in entries]

# What the dialog offers must be installable: the file has to be there.
check("every listed entry has its bundle on disk",
	sorted(n for n in listed if not os.path.isfile(os.path.join(LIB, n))), [])
# The other direction: a bundle nobody can see in the dialog is dead weight in the APK.
check("every bundled add-on is listed", sorted(n for n in bundles if n not in listed), [])
check("entries and bundles are the same count", len(entries), len(bundles))
# Two entries naming one file would install it twice and hide the other one.
check("no file is listed twice", sorted(n for n in listed if listed.count(n) > 1), [])
# The dialog reads these three fields straight out of the JSON; an empty one is a blank line in
# a list a blind user is navigating by ear.
check("every entry has a file, name, summary and version",
	[e.get("name", "?") for e in entries
		if not all(e.get(k) for k in ("file", "name", "summary", "version"))], [])

print("%d failed" % fails)
sys.exit(1 if fails else 0)
