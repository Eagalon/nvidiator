# Nvidiator Android: tests for the self-repair scanner. It must find the problems Nvidiator
# has really seen and fix what it safely can, and never raise.
# Run: python3.13 tests/test_health.py

import json
import os
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src", "main", "python"))

fails = 0


def check(name, got, wanted):
	global fails
	if got == wanted:
		print("PASS %s: %r" % (name, got))
	else:
		fails += 1
		print("FAIL %s: %r  wanted %r" % (name, got, wanted))


PLUGIN_OK = '''
import globalPluginHandler
class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	pass
'''

# A plugin whose constructor raises: the add-on is turned off at load, like a real bug.
PLUGIN_BROKEN = '''
import globalPluginHandler
class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	def __init__(self):
		raise RuntimeError("the bug")
'''


def makeBundle(tmp, name, body):
	path = os.path.join(tmp, name + ".nvda-addon")
	with zipfile.ZipFile(path, "w") as z:
		z.writestr("manifest.ini", "name = %s\nsummary = %s\nversion = 1.0\n" % (name, name))
		z.writestr("globalPlugins/%s.py" % name, body)
	return path


tmp = tempfile.mkdtemp()
addonsDir = os.path.join(tmp, "addons")
os.makedirs(addonsDir)

from nvidiator import compat

compat.install()
compat.setAddonsDir(addonsDir)
import addonHandler

try:
	addonHandler.initialize(addonsDir)
	addonHandler.installBundle(makeBundle(tmp, "good", PLUGIN_OK))
	addonHandler.installBundle(makeBundle(tmp, "buggy", PLUGIN_BROKEN))
	failures = json.loads(addonHandler.restart())
	check("buggy add-on reported as failed", [f["name"] for f in failures], ["buggy"])
	check("buggy add-on is disabled", "buggy" in addonHandler._state["disabled"], True)

	from nvidiator import healthScanner

	# 1. A healthy install with one failed add-on: the scanner retries it (it still fails) and
	#    reports it as not fixed, but never raises and leaves the good add-on alone.
	rep = json.loads(healthScanner.scan(os.path.join(tmp, "cache"), auto=True))
	byId = {p["id"]: p for p in rep["problems"]}
	check("still-failing add-on reported", byId.get("failed_still", {}).get("fixed"), False)
	check("its reason is kept", "the bug" in (byId.get("failed_still", {}).get("detail") or ""), True)
	check("good add-on still running", addonHandler._running.get("good") is not None, True)

	# 2. The bug is fixed (as an update of Nvidiator or of the add-on would): on the next scan
	#    the failed add-on runs again, by itself.
	with open(os.path.join(addonsDir, "buggy", "globalPlugins", "buggy.py"), "w") as f:
		f.write(PLUGIN_OK)
	rep = json.loads(healthScanner.scan(os.path.join(tmp, "cache"), auto=True))
	byId = {p["id"]: p for p in rep["problems"]}
	check("recovered add-on reported as fixed", byId.get("failed_recovered", {}).get("fixed"), True)
	check("buggy add-on now running", addonHandler._running.get("buggy") is not None, True)
	check("it is off the failed list", "buggy" in addonHandler._state.get("failed", {}), False)

	# 3. A state file that will not read: backed up and rebuilt.
	with open(addonHandler._stateFile, "w") as f:
		f.write("{not json")
	addonHandler._loadState()
	rep = json.loads(healthScanner.scan(os.path.join(tmp, "cache"), auto=True))
	byId = {p["id"]: p for p in rep["problems"]}
	check("corrupt state file repaired", byId.get("state_corrupt", {}).get("fixed"), True)
	check("backup kept", os.path.isfile(addonHandler._stateFile + ".broken"), True)
	check("add-ons found again", "good" in addonHandler._installed, True)

	# 4. State out of step with the folders: an add-on folder the state forgot.
	del addonHandler._installed["good"]
	rep = json.loads(healthScanner.scan(os.path.join(tmp, "cache"), auto=True))
	byId = {p["id"]: p for p in rep["problems"]}
	check("list rebuilt", byId.get("state_sync", {}).get("fixed"), True)
	check("good add-on known again", "good" in addonHandler._installed, True)

	# 5. A settings file that will not read: backed up and reset to defaults.
	settingsPath = os.path.join(addonsDir, ".settings.json")
	with open(settingsPath, "w") as f:
		f.write("]}broken{")
	rep = json.loads(healthScanner.scan(os.path.join(tmp, "cache"), auto=True))
	byId = {p["id"]: p for p in rep["problems"]}
	check("corrupt settings repaired", byId.get("settings_corrupt", {}).get("fixed"), True)
	check("settings backup kept", os.path.isfile(settingsPath + ".broken"), True)
	import config

	check("settings storage reads again", config.conf._stored, {})

	# 6. A store cache that will not read: deleted so it is fetched again.
	cacheStore = os.path.join(tmp, "cache", "addonStore")
	os.makedirs(cacheStore, exist_ok=True)
	with open(os.path.join(cacheStore, "en_all_latest.json"), "w") as f:
		f.write("nope{")
	with open(os.path.join(cacheStore, "good.json"), "w") as f:
		f.write("{}")
	rep = json.loads(healthScanner.scan(os.path.join(tmp, "cache"), auto=True))
	byId = {p["id"]: p for p in rep["problems"]}
	check("corrupt store cache removed", byId.get("store_cache", {}).get("fixed"), True)
	check("good cache kept", os.path.isfile(os.path.join(cacheStore, "good.json")), True)
	check("broken cache gone", os.path.exists(os.path.join(cacheStore, "en_all_latest.json")), False)

	# 7. A healthy phone says so.
	rep = json.loads(healthScanner.scan(os.path.join(tmp, "cache"), auto=True))
	check("healthy when nothing is wrong", rep["healthy"], True)
	check("nothing to report", rep["problems"], [])

	# 8. The report always has the same shape.
	for key in ("healthy", "problems", "fixedCount", "unfixed", "auto", "at"):
		check("report has %s" % key, key in rep, True)

	# 9. An enabled add-on that is not running is started on the spot.
	addonHandler._running.pop("good", None)
	rep = json.loads(healthScanner.scan(os.path.join(tmp, "cache"), auto=True))
	byId = {p["id"]: p for p in rep["problems"]}
	check("not-running add-on started", byId.get("not_running", {}).get("fixed"), True)
	check("it runs now", addonHandler._running.get("good") is not None, True)

	# 11. Leftovers: old half-finished downloads and temporary packages are removed; a download
	#     that may still be running, and a package the user is about to install, are left alone.
	cache = os.path.join(tmp, "cache")
	downloads = os.path.join(cache, "addonDownloads")
	os.makedirs(downloads, exist_ok=True)
	oldDownload = os.path.join(downloads, "half.nvda-addon")
	with open(oldDownload, "w") as f:
		f.write("x" * 2048)
	os.utime(oldDownload, (0, 0))
	freshDownload = os.path.join(downloads, "running.nvda-addon")
	with open(freshDownload, "w") as f:
		f.write("x" * 10)
	leftoverTmp = os.path.join(addonsDir, "update.tmp")
	with open(leftoverTmp, "w") as f:
		f.write("x" * 10)
	rep = json.loads(healthScanner.scan(cache, auto=True))
	byId = {p["id"]: p for p in rep["problems"]}
	check("leftovers reported as fixed", byId.get("leftovers", {}).get("fixed"), True)
	check("old download removed", os.path.exists(oldDownload), False)
	check("download still running kept", os.path.isfile(freshDownload), True)
	check("temporary package removed", os.path.exists(leftoverTmp), False)

	# 12. A log that has grown past 5 MB is cut to its last 1 MB, and the newest lines survive.
	import logHandler

	logPath = os.path.join(tmp, "nvda.log")
	with open(logPath, "wb") as f:
		f.write(b"o" * (6 * 1024 * 1024))
		f.write(b"THE NEWEST LINE")
	hadLogPath = hasattr(logHandler, "_logPath")
	oldLogPath = getattr(logHandler, "_logPath", None)
	logHandler._logPath = logPath
	try:
		rep = json.loads(healthScanner.scan(cache, auto=True))
		byId = {p["id"]: p for p in rep["problems"]}
		check("big log reported as fixed", byId.get("log_big", {}).get("fixed"), True)
		size = os.path.getsize(logPath)
		check("log cut to about 1 MB", 1024 * 1024 - 100 <= size <= 1024 * 1024 + 100, True)
		with open(logPath, "rb") as f:
			check("newest lines kept", f.read().endswith(b"THE NEWEST LINE"), True)
	finally:
		if hadLogPath:
			logHandler._logPath = oldLogPath
		else:
			del logHandler._logPath

	# 13. NVDA's own settings file, when it is a different file from ours: a damaged one is
	#     backed up and written again, so changes start being kept.
	mainPath = os.path.join(tmp, "nvda.ini")
	with open(mainPath, "w") as f:
		f.write("{not json at all")
	oldConfPath = config.conf._path
	config.conf._path = mainPath
	try:
		rep = json.loads(healthScanner.scan(cache, auto=True))
		byId = {p["id"]: p for p in rep["problems"]}
		check("damaged settings file repaired", byId.get("config_corrupt", {}).get("fixed"), True)
		check("damaged file kept as .broken", os.path.isfile(mainPath + ".broken"), True)
		with open(mainPath) as f:
			json.load(f)
		check("settings file reads again", True, True)
	finally:
		config.conf._path = oldConfPath

	# 14. One check that trips no longer stops the ones after it: the report says which check
	#     could not finish, and the problems the other checks found are still there.
	oldSynth = healthScanner._checkSynth


	def boom(problems):
		raise RuntimeError("this check broke")

	healthScanner._checkSynth = boom
	try:
		with open(oldDownload, "w") as f:
			f.write("x" * 10)
		os.utime(oldDownload, (0, 0))
		rep = json.loads(healthScanner.scan(cache, auto=True))
	finally:
		healthScanner._checkSynth = oldSynth
	byId = {p["id"]: p for p in rep["problems"]}
	check("broken check reported", "scanner_error" in byId, True)
	check("it names the check that broke", "synthesizer" in byId.get("scanner_error", {}).get("summary", ""), True)
	check("checks after it still ran", byId.get("leftovers", {}).get("fixed"), True)

	# 10. The scanner survives a nonsense cache path and an empty environment.
	rep = json.loads(healthScanner.scan("/nonexistent/path/here", auto=True))
	check("nonsense cache path is safe", "healthy" in rep, True)
finally:
	addonHandler.terminate()
	shutil.rmtree(tmp, ignore_errors=True)

print("%d failed" % fails)
sys.exit(1 if fails else 0)
