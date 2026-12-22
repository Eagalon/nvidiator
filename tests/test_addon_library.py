"""The offline add-on library is complete, unmodified, and attributed.

Run with Python 3:  python3 tests/test_addon_library.py

Issue #1, from James-NelsonDev, found the opposite problem: library.json listed 23 add-ons but only
20 bundles shipped, so navSounds 2.3.0, phoneticPunctuation 3.0.8 and clock 20260906.0.0 had no file
behind them and "Install all" always ended with "3 add-on(s) could not be installed. 20 installed".
A screen reader user cannot tell that permanent failure from a real one.

His first proposal was to drop the three entries. The owner chose the other way: the three add-ons
are real and published, so they are bundled, and the check is strengthened rather than removed.

This file now checks, for every entry:
- the bundle is on disk;
- its SHA-256 matches the hash recorded in library.json, which for twenty of the twenty-three is
  the hash NV Access's own catalogue publishes for that exact version, and for the other three is a
  pin of the bytes that are bundled (see NOTICE.md);
- the licence and the source are recorded, because these are other people's work being
  redistributed;
and for the library as a whole: nothing is listed twice, nothing on disk is unlisted, and every
bundle has a row in NOTICE.md.

The hash check is what makes this more than a file-exists check: a bundle that is silently replaced
or corrupted fails here, and so does one whose recorded hash no longer matches its bytes.
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "..", "src", "main", "assets", "addonLibrary")
INDEX = os.path.join(LIB, "library.json")
NOTICE = os.path.join(LIB, "NOTICE.md")

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


def sha256(path):
	h = hashlib.sha256()
	with open(path, "rb") as f:
		for block in iter(lambda: f.read(1 << 20), b""):
			h.update(block)
	return h.hexdigest()


entries = json.load(open(INDEX, encoding="utf-8"))
notice = open(NOTICE, encoding="utf-8").read() if os.path.exists(NOTICE) else ""
check("library.json is a list", isinstance(entries, list), True)

on_disk = sorted(f for f in os.listdir(LIB) if f.endswith(".nvda-addon"))
listed = [e.get("file") for e in entries]

incomplete = [e.get("file") for e in entries
              if not all(str(e.get(k, "")).strip() for k in ("file", "name", "summary", "version", "author"))]
check("every entry has file, name, summary, version and author", incomplete, [])
check("no bundle is listed twice", len(listed) - len(set(listed)), 0)

missing = sorted(f for f in listed if not os.path.isfile(os.path.join(LIB, f)))
check("every listed bundle is on disk", missing, [])
unlisted = sorted(set(on_disk) - set(listed))
check("every bundle on disk is listed", unlisted, [])
check("the list and the folder have the same size", len(listed), len(on_disk))

# The hash is the point: it catches a bundle that was replaced, truncated or corrupted.
bad_hash = []
no_hash = []
for e in entries:
	f = e.get("file", "")
	want = str(e.get("sha256", "")).strip().lower()
	path = os.path.join(LIB, f)
	if not want:
		no_hash.append(f)
	elif os.path.isfile(path) and sha256(path) != want:
		bad_hash.append(f)
check("every entry records a sha256", no_hash, [])
check("every bundle matches the hash recorded for it", bad_hash, [])

# These are other people's add-ons; the licence and the source have to be recorded with them.
no_licence = [e.get("file") for e in entries if not str(e.get("license", "")).strip()]
no_source = [e.get("file") for e in entries if not str(e.get("source", "")).strip()]
check("every entry records a licence", no_licence, [])
check("every entry records a source", no_source, [])

# And the notice file has to cover them, or the attribution is missing where it matters.
not_in_notice = [f for f in listed if f.rsplit(".", 1)[0] not in notice and str(
	next((e.get("name", "") for e in entries if e.get("file") == f), "")) not in notice]
check("NOTICE.md covers every listed bundle", not_in_notice, [])
check("NOTICE.md says where the hashes came from", "catalogue" in notice, True)

print("%d failed" % fails)
sys.exit(1 if fails else 0)
