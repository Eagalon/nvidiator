# Nvidiator Android: builds the Add-on Store's compatibility list.
#
# Downloads NV Access's official add-on catalogue, downloads every add-on package it points at,
# and checks each package with nvidiator/addonAnalysis.py (folders and imports against the modules
# Nvidiator has). The result is written to src/main/python/nvidiator/addonSupport.py, which the
# online store reads: only add-ons whose modules exist on Android are listed or installable.
#
# Run on a computer with network access, from the project root:
#   python3 tools/build_addon_support.py
#
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.

import concurrent.futures
import datetime
import json
import os
import sys
import time
import urllib.request
import warnings

warnings.filterwarnings("ignore", category=SyntaxWarning)

HERE = os.path.dirname(os.path.abspath(__file__))
PYROOT = os.path.normpath(os.path.join(HERE, "..", "src", "main", "python"))
sys.path.insert(0, PYROOT)

from nvidiator import addonAnalysis, storeClient  # noqa: E402

CATALOGUE_URL = "https://nvaccess.org/addonStore/en/all/latest.json"
OUT = os.path.join(PYROOT, "nvidiator", "addonSupport.py")
REPORT = "/home/user/store_report.json"
USER_AGENT = "Nvidiator-Android (unofficial NVDA add-on client)"
WORKERS = 4

#: The app's channel preference when one package stands for an add-on in the report summary.
CHANNEL_ORDER = {"stable": 0, "beta": 1, "dev": 2}


def fetchCatalogue() -> list:
	req = urllib.request.Request(CATALOGUE_URL, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"})
	with urllib.request.urlopen(req, timeout=60) as r:
		raw = json.loads(r.read().decode("utf-8"))
	entries = storeClient._normalise(raw, "en")
	if not entries:
		raise SystemExit("The catalogue was empty or unreadable.")
	return entries


def download(url: str) -> bytes:
	"""The package bytes for a URL. The bytes are not kept: with hundreds of packages the cache
	would eat the machine's memory (the scan runs on modest hardware)."""
	last = None
	for attempt in range(3):
		try:
			req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"})
			with urllib.request.urlopen(req, timeout=90) as r:
				data = r.read(200 * 1024 * 1024 + 1)
			if len(data) > 200 * 1024 * 1024:
				raise ValueError("package too big")
			return data
		except Exception as e:  # network hiccups should not drop an add-on
			last = e
			time.sleep(1.5 * (attempt + 1))
	raise last if last else RuntimeError("download failed")


#: Where finished checks are kept, so an interrupted scan resumes instead of starting over.
CHECKPOINT = "/home/user/store_scan_checkpoint.json"


def loadCheckpoint() -> dict:
	try:
		with open(CHECKPOINT, encoding="utf-8") as f:
			data = json.load(f)
		return data if isinstance(data, dict) else {}
	except (OSError, ValueError):
		return {}


def saveCheckpoint(results: dict) -> None:
	try:
		tmp = CHECKPOINT + ".tmp"
		with open(tmp, "w", encoding="utf-8") as f:
			json.dump(results, f)
		os.replace(tmp, CHECKPOINT)
	except OSError:
		pass


def main() -> int:
	entries = fetchCatalogue()
	print("catalogue: %d add-on entries (%d ids)" % (len(entries), len({e['id'] for e in entries})))
	urls = sorted({e["url"] for e in entries if e.get("url")})
	results: dict = loadCheckpoint()
	pending = [u for u in urls if u not in results]
	print("packages to check: %d (%d already done)" % (len(pending), len(urls) - len(pending)))
	failed: list = []

	def check(url: str):
		try:
			return url, addonAnalysis.analyseBytes(download(url)), None
		except Exception as e:
			return url, None, str(e)

	done = 0
	with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
		futs = [pool.submit(check, u) for u in pending]
		for fut in concurrent.futures.as_completed(futs):
			url, res, err = fut.result()
			done += 1
			if res is None:
				failed.append((url, err))
			else:
				results[url] = res
			if done % 25 == 0:
				saveCheckpoint(results)
				print("  checked %d/%d" % (done, len(pending)), flush=True)

	# One more pass for anything the network dropped.
	if failed:
		print("retrying %d downloads..." % len(failed))
		still = []
		for url, _err in failed:
			try:
				results[url] = addonAnalysis.analyseBytes(download(url))
			except Exception as e2:
				still.append((url, str(e2)))
		failed = still
	saveCheckpoint(results)

	# Map results onto (id, channel) entries.
	supported: dict = {}
	reasons: dict = {}
	for e in entries:
		res = results.get(e["url"])
		if res is None:
			continue  # never listed when its package could not be checked
		if res["support"] in ("full", "partial"):
			supported.setdefault(e["id"], {})[e["channel"]] = res["support"]
		else:
			reason = res["reason"]
			reasons[reason] = reasons.get(reason, 0) + 1

	today = datetime.date.today().isoformat()
	lines = [
		"# Nvidiator Android: which add-ons from NV Access's official Add-on Store can run here.",
		"# Generated by tools/build_addon_support.py on %s from %s." % (today, CATALOGUE_URL),
		"# Each package was checked with nvidiator/addonAnalysis.py: 'full' runs as written,",
		"# 'partial' runs but some parts (Windows-only) do nothing. An add-on or channel missing",
		"# from this list is not offered by the online store, because its modules are not here.",
		"# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.",
		"",
		'GENERATED = "%s"' % today,
		'CATALOGUE = "%s"' % CATALOGUE_URL,
		"",
		"SUPPORTED = {",
	]
	for addonId in sorted(supported):
		channels = supported[addonId]
		parts = ", ".join('%r: "%s"' % (ch, channels[ch]) for ch in sorted(channels, key=lambda c: CHANNEL_ORDER.get(c, 9)))
		lines.append("\t%r: {%s}," % (addonId, parts))
	lines += [
		"}",
		"",
		"",
		"def status(addonId, channel=\"stable\"):",
		"\t\"\"\"'full' or 'partial' when this add-on and channel were checked and can run on",
		"\tAndroid; None when the store must keep it out of the list.\"\"\"",
		"\treturn SUPPORTED.get(str(addonId), {}).get(str(channel))",
		"",
	]
	with open(OUT, "w", encoding="utf-8") as f:
		f.write("\n".join(lines))

	kept = sum(len(v) for v in supported.values())
	print()
	print("written: %s" % OUT)
	print("kept %d add-on/channel entries of %d" % (kept, len(entries)))
	print("refused %d (distinct reasons: %d)" % (sum(reasons.values()), len(reasons)))
	for reason, count in sorted(reasons.items(), key=lambda kv: -kv[1])[:15]:
		print("  %3d  %s" % (count, reason[:110]))
	with open(REPORT, "w", encoding="utf-8") as f:
		json.dump(
			{
				"generated": today,
				"entries": len(entries),
				"kept": kept,
				"unsupported": sum(reasons.values()),
				"failed_downloads": [u for u, _ in failed],
				"reasons": reasons,
				"supported": supported,
				"results": {u: results[u] for u in results},
			},
			f,
			indent=1,
		)
	print("report: %s" % REPORT)
	return 1 if failed else 0


if __name__ == "__main__":
	sys.exit(main())
