"""The catalogue that ships in the APK is present, small, and says what it claims.

Run with Python 3:  python3 tests/test_addon_catalogue_snapshot.py

The APK carries a trimmed copy of NV Access's add-on catalogue so that a first run with no network
still lists add-ons instead of showing an empty screen. tools/build_catalogue_snapshot.py builds it
from the live catalogue at build time and is not committed, so this test is the thing that says
whether the file a build is about to ship is real:

- it exists, and it is a list of a sensible size;
- every entry carries the fields the store needs, a SHA-256 that is a SHA-256, and an https
  download address, because an entry the app cannot verify is worse than no entry;
- it carries no descriptions or changelogs, which is what keeps it small;
- the store actually uses it when there is no saved copy and no network, and says so.
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
SNAPSHOT = os.path.join(ROOT, "src", "main", "assets", "addonStore", "catalogue-en.json")
sys.path.insert(0, os.path.join(ROOT, "src", "main", "python"))

MIN_ENTRIES = 100
MAX_BYTES = 2 * 1024 * 1024

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


if not os.path.isfile(SNAPSHOT):
	print("FAIL the catalogue snapshot is not in this tree: %s" % os.path.relpath(SNAPSHOT, ROOT))
	print("     Run: python3 tools/build_catalogue_snapshot.py")
	print("1 failed")
	sys.exit(1)

size = os.path.getsize(SNAPSHOT)
check("the snapshot is under the size limit", size <= MAX_BYTES, True)
check("and it is not empty", size > 1000, True)

with open(SNAPSHOT, encoding="utf-8") as f:
	entries = json.load(f)

check("the snapshot is a list", isinstance(entries, list), True)
check("it holds a full catalogue, not a fragment", len(entries) >= MIN_ENTRIES, True)

missing = []
badhash = []
badurl = []
fat = []
for e in entries:
	for k in ("id", "name", "version", "channel", "url", "sha256"):
		if not e.get(k):
			missing.append("%s %s" % (e.get("id") or "?", k))
	sha = str(e.get("sha256", "")).lower()
	if len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
		badhash.append(e.get("id"))
	if not str(e.get("url", "")).lower().startswith("https://"):
		badurl.append(e.get("id"))
	if e.get("description") or e.get("changelog"):
		fat.append(e.get("id"))

check("every entry has the fields the store needs", missing[:5], [])
check("every entry carries a real SHA-256", badhash[:5], [])
check("every entry downloads over https", badurl[:5], [])
check("no entry carries a description or changelog", fat[:5], [])

# The store must actually use it, and say that it did, when there is nothing else to use.
from nvidiator import storeClient

real_base = storeClient.BASE_URL
try:
	storeClient.BASE_URL = "https://127.0.0.1:9/addonStore"  # nothing listens here
	answer = json.loads(storeClient.loadCatalogueJson(tempfile.mkdtemp(), "en_GB", False, SNAPSHOT))
finally:
	storeClient.BASE_URL = real_base

check("with no network and no saved copy the store answers from the snapshot", answer.get("source"), "bundled")
check("and it lists the same add-ons", answer.get("count"), len(entries))
check("and searching the snapshot works", json.loads(storeClient.search("weather", limit=1)).get("total", 0) > 0, True)

print("0 failed" if fails == 0 else "%d failed" % fails)
sys.exit(0 if fails == 0 else 1)
