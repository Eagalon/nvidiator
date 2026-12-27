#!/usr/bin/env python3
"""Builds the offline add-on catalogue that ships inside the APK.

Run with Python 3:  python3 tools/build_catalogue_snapshot.py

Why this exists: the app's add-on store reads NV Access's catalogue over the network. On a first
run with no network there is no saved copy to fall back on, so the store opened empty and said it
could not reach the server. A blind person met an empty list with no way to know what was missing.
This writes a small copy of the catalogue into the APK's assets, which the store uses only when
there is no saved copy and no network.

It is generated at build time, from the live catalogue, so it cannot describe an add-on that is no
longer there: the build fails if the catalogue cannot be fetched, or if any entry in it has no
checksum or no download address.

Only what the store needs to list an add-on and to verify it is kept - id, name, publisher,
version, channel, download URL, SHA-256 and the two compatibility fields. No descriptions, no
changelogs, no translations: those live in the live catalogue, which replaces this copy as soon as
one fetch succeeds.

    python3 tools/build_catalogue_snapshot.py                       # writes the default file
    python3 tools/build_catalogue_snapshot.py --lang de --out /tmp/catalogue-de.json
    python3 tools/build_catalogue_snapshot.py --url https://example.invalid/x.json   # fails loudly
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "src", "main", "python"))

BASE_URL = "https://nvaccess.org/addonStore"
CHANNEL = "all"
API_VERSION = "latest"
DEFAULT_OUT = os.path.join(ROOT, "src", "main", "assets", "addonStore", "catalogue-en.json")
#: The smallest list worth shipping. Far below today's 861, and well above anything that would mean
#: the server answered with a fragment.
MIN_ENTRIES = 100
#: What the app is willing to spend on this. The file today is about 200 KB.
MAX_BYTES = 2 * 1024 * 1024

KEEP = ("id", "name", "publisher", "version", "channel", "url", "sha256", "minNVDA", "lastTested")


def fetch(url):
	req = urllib.request.Request(url, headers={
		"User-Agent": "Nvidiator-Android catalogue snapshot",
		"Accept-Encoding": "identity",
	})
	try:
		with urllib.request.urlopen(req, timeout=60) as r:
			return json.loads(r.read().decode("utf-8"))
	except (urllib.error.URLError, urllib.error.HTTPError, OSError, ValueError) as e:
		sys.exit("::error::the add-on catalogue could not be fetched from %s: %s\n"
			"The APK must not ship a stale or invented catalogue, so this build stops here." % (url, e))


def main():
	ap = argparse.ArgumentParser(description=__doc__)
	ap.add_argument("--lang", default="en")
	ap.add_argument("--url", default=None, help="overrides the catalogue address")
	ap.add_argument("--out", default=None)
	ap.add_argument("--base", default=BASE_URL)
	args = ap.parse_args()

	out = args.out or DEFAULT_OUT
	url = args.url or "%s/%s/%s/%s.json" % (args.base, args.lang, CHANNEL, API_VERSION)
	raw = fetch(url)

	# The app's own normaliser, so the snapshot and a live fetch have exactly the same shape and
	# the same version ordering. Imported here rather than copied, because a copy would drift.
	from nvidiator import storeClient

	entries = storeClient._normalise(raw, args.lang)
	if len(entries) < MIN_ENTRIES:
		sys.exit("::error::the catalogue at %s held %d add-ons, which is too few to ship. The build stops here."
			% (url, len(entries)))

	trimmed = []
	bad = []
	for e in entries:
		missing = [k for k in ("id", "name", "version", "channel", "url", "sha256") if not e.get(k)]
		if missing:
			bad.append("%s %s: no %s" % (e.get("id") or "?", e.get("version") or "?", ", ".join(missing)))
			continue
		sha = str(e["sha256"]).lower()
		if len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
			bad.append("%s %s: the checksum is not a SHA-256" % (e["id"], e["version"]))
			continue
		if not str(e["url"]).lower().startswith("https://"):
			bad.append("%s %s: the download address is not https" % (e["id"], e["version"]))
			continue
		trimmed.append({k: e.get(k, "") for k in KEEP})

	if bad:
		sys.exit("::error::%d catalogue entries cannot be shipped, because the app could not verify them:\n  %s"
			% (len(bad), "\n  ".join(bad[:20])))

	os.makedirs(os.path.dirname(out), exist_ok=True)
	tmp = out + ".tmp"
	with open(tmp, "w", encoding="utf-8") as f:
		json.dump(trimmed, f, ensure_ascii=False, separators=(",", ":"))
	os.replace(tmp, out)

	size = os.path.getsize(out)
	if size > MAX_BYTES:
		sys.exit("::error::the snapshot came out at %d bytes, over the %d byte limit. Trim the fields rather "
			"than shipping it." % (size, MAX_BYTES))
	print("Wrote %s: %d add-ons, %d bytes, from %s" % (os.path.relpath(out, ROOT), len(trimmed), size, url))


if __name__ == "__main__":
	main()
