"""The offline add-on library lists only bundles that are actually there.

Run with Python 3:  python3 tests/test_addon_library.py

Issue #1, from James-NelsonDev: src/main/assets/addonLibrary/library.json listed 23 add-ons but
only 20 bundles ship. navSounds 2.3.0, phoneticPunctuation 3.0.8 and clock 20260906.0.0 had no
file behind them, so "Install all" always finished with "3 add-on(s) could not be installed. 20
installed", and a screen reader user cannot tell that permanent failure from a real one.

The fix is to keep the list and the folder in step, and to make the check a test rather than a
habit, so the next drift is a red build. The bundles themselves are other authors' work; they are
not ours to redistribute, so the entries went, not the files.

This fails on the old tree: library.json listed three files that were not there.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "..", "src", "main", "assets", "addonLibrary")
INDEX = os.path.join(LIB, "library.json")

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


entries = json.load(open(INDEX, encoding="utf-8"))
check("library.json is a list", isinstance(entries, list), True)

on_disk = sorted(f for f in os.listdir(LIB) if f.endswith(".nvda-addon"))
listed = [e.get("file") for e in entries]

# Every entry is complete enough to show in the list.
incomplete = [e.get("file") for e in entries
              if not all(str(e.get(k, "")).strip() for k in ("file", "name", "summary", "version", "author"))]
check("every entry has file, name, summary, version and author", incomplete, [])

# Nothing is listed twice: a duplicate would install twice and read as two add-ons.
check("no bundle is listed twice", len(listed) - len(set(listed)), 0)

# The point of the issue: every listed bundle exists.
missing = sorted(f for f in listed if not os.path.isfile(os.path.join(LIB, f)))
check("every listed bundle is on disk", missing, [])

# And nothing on disk is unreachable from the list, which is the same drift the other way.
unlisted = sorted(set(on_disk) - set(listed))
check("every bundle on disk is listed", unlisted, [])

check("the list and the folder have the same size", len(listed), len(on_disk))

print("%d failed" % fails)
sys.exit(1 if fails else 0)
