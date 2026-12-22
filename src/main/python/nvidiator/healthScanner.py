# Nvidiator Android: the self-repair scanner. NVDA on Windows has no such thing; Nvidiator
# looks for the problems it has actually run into - add-ons turned off by an error, settings
# files that will not read, a corrupt store cache, add-ons the state file forgot - and fixes
# what it safely can, then reports everything in plain words. Runs by itself when the screen
# reader starts, and with the "Scan for problems" command (Input gestures).
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.

import json
import os
import shutil
import time

from logHandler import log


def _settingsPath():
	import addonHandler

	return os.path.join(addonHandler._addonsDir, ".settings.json")


def _checkStateFile(problems):
	"""A state file that will not read means no add-on remembers anything. It is backed up and
	the add-on list is rebuilt from the folders on disk."""
	import addonHandler

	path = getattr(addonHandler, "_stateFile", "")
	if not path or not os.path.isfile(path):
		return
	try:
		with open(path, encoding="utf-8") as f:
			json.load(f)
		return
	except (OSError, ValueError):
		pass
	try:
		shutil.copy2(path, path + ".broken")
		addonHandler._loadState()  # starts fresh when the file is unreadable
		addonHandler._scanInstalled()
		addonHandler._saveState()
		problems.append({
			"id": "state_corrupt",
			"summary": "The add-on state file was damaged, so add-ons had forgotten they were on.",
			"severity": "high",
			"fixed": True,
			"detail": "The old file was kept as %s.broken and the add-on list was rebuilt." % path,
		})
	except Exception:
		log.error("Could not repair the add-on state file", exc_info=True)
		problems.append({
			"id": "state_corrupt",
			"summary": "The add-on state file is damaged and could not be repaired.",
			"severity": "high",
			"fixed": False,
			"detail": "",
		})


def _checkStateSync(problems):
	"""Folders on disk that the state does not know, or state entries whose folder is gone."""
	import addonHandler

	if not addonHandler._addonsDir or not os.path.isdir(addonHandler._addonsDir):
		return
	onDisk = set()
	for entry in os.listdir(addonHandler._addonsDir):
		path = os.path.join(addonHandler._addonsDir, entry)
		if not entry.startswith(".") and os.path.isfile(os.path.join(path, addonHandler.MANIFEST_FILENAME)):
			onDisk.add(entry)
	inState = set(addonHandler._installed)
	if onDisk == inState:
		return
	missing = sorted(onDisk - inState)
	stale = sorted(inState - onDisk)
	try:
		addonHandler._scanInstalled()
		problems.append({
			"id": "state_sync",
			"summary": "The add-on list was out of step with the add-ons on the phone.",
			"severity": "medium",
			"fixed": True,
			"detail": ("Found again: %s. " % ", ".join(missing) if missing else "")
			+ ("Forgotten: %s." % ", ".join(stale) if stale else ""),
		})
	except Exception:
		log.error("Could not rebuild the add-on list", exc_info=True)
		problems.append({
			"id": "state_sync",
			"summary": "The add-on list is out of step with the add-ons on the phone.",
			"severity": "medium",
			"fixed": False,
			"detail": "",
		})


def _checkFailedAddons(problems):
	"""Add-ons an error turned off get another chance: a newer Nvidiator may have the part they
	needed. One that loads now is fixed; one that still fails stays off with its reason."""
	import addonHandler

	failed = dict(addonHandler._state.get("failed", {}))
	if not failed:
		return
	for name in list(failed):
		if name in addonHandler._state.get("disabled", []):
			addonHandler._state["disabled"].remove(name)
	addonHandler._failures.clear()
	addonHandler._saveState()  # restart re-reads this file: the enabling must be on disk
	try:
		failures = json.loads(addonHandler.restart())
	except Exception:
		log.error("The retry of failed add-ons did not finish", exc_info=True)
		failures = [{"name": n, "summary": n} for n in failed]
	still = {f.get("name") for f in failures}
	fixedNames = [n for n in failed if n not in still]
	if fixedNames:
		# The saved failure must go too, or the next start remembers it even though the
		# add-on now runs.
		for name in fixedNames:
			addonHandler._state.get("failed", {}).pop(name, None)
			addonHandler._failures.pop(name, None)
			if name in addonHandler._state.get("disabled", []):
				addonHandler._state["disabled"].remove(name)
		addonHandler._saveState()
	if fixedNames:
		summaries = []
		for name in fixedNames:
			addon = addonHandler._installed.get(name)
			summaries.append(addon.manifest.get("summary", name) if addon else name)
		problems.append({
			"id": "failed_recovered",
			"summary": "Add-on(s) that had stopped with an error run again now: %s." % ", ".join(summaries),
			"severity": "medium",
			"fixed": True,
			"detail": "They are given another chance each time the screen reader starts, because an update may have fixed what was wrong.",
		})
	if still:
		names = []
		for name in sorted(still):
			addon = addonHandler._installed.get(name)
			names.append(addon.manifest.get("summary", name) if addon else name)
		reasons = "; ".join("%s: %s" % (n, addonHandler._failures.get(n, "")) for n in sorted(still))
		problems.append({
			"id": "failed_still",
			"summary": "Add-on(s) still cannot run: %s." % ", ".join(names),
			"severity": "medium",
			"fixed": False,
			"detail": reasons,
		})


def _checkEnabledNotRunning(problems):
	"""An add-on that says enabled but is not actually running is loaded on the spot."""
	import addonHandler

	for name, addon in list(addonHandler._installed.items()):
		if name in addonHandler._running or addon.isDisabled or name in addonHandler._failures:
			continue
		try:
			addonHandler._loadAddon(addon)
			problems.append({
				"id": "not_running",
				"summary": "%s was marked on but was not running; it is running now."
				% addon.manifest.get("summary", name),
				"severity": "medium",
				"fixed": True,
				"detail": "",
			})
		except Exception as e:
			addonHandler._failAndDisable(name, addonHandler._plainReason(e))
			problems.append({
				"id": "not_running",
				"summary": "%s was marked on but would not start." % addon.manifest.get("summary", name),
				"severity": "medium",
				"fixed": False,
				"detail": addonHandler._plainReason(e),
			})


def _checkSettingsFile(problems):
	"""Add-on settings live in .settings.json. A file that will not read is backed up and the
	settings start clean, so add-ons work again with their defaults."""
	path = _settingsPath()
	if not os.path.isfile(path):
		return
	try:
		with open(path, encoding="utf-8") as f:
			json.load(f)
		return
	except (OSError, ValueError):
		pass
	try:
		shutil.copy2(path, path + ".broken")
		os.remove(path)
		try:
			import config

			config.conf.setStorage(path)
			config.conf.save()
		except Exception:
			log.error("Could not reset the add-on settings storage", exc_info=True)
		problems.append({
			"id": "settings_corrupt",
			"summary": "The add-on settings file was damaged; settings are back to their defaults.",
			"severity": "high",
			"fixed": True,
			"detail": "The old file was kept as %s.broken." % path,
		})
	except Exception:
		log.error("Could not repair the add-on settings file", exc_info=True)
		problems.append({
			"id": "settings_corrupt",
			"summary": "The add-on settings file is damaged and could not be repaired.",
			"severity": "high",
			"fixed": False,
			"detail": "",
		})


def _checkStoreCache(cacheDir, problems):
	"""A store list cache that will not read is deleted, so the next store visit fetches it again."""
	if not cacheDir:
		return
	storeDir = os.path.join(cacheDir, "addonStore")
	if not os.path.isdir(storeDir):
		return
	for entry in sorted(os.listdir(storeDir)):
		if not entry.endswith(".json"):
			continue
		path = os.path.join(storeDir, entry)
		try:
			with open(path, encoding="utf-8") as f:
				json.load(f)
		except (OSError, ValueError):
			try:
				os.remove(path)
				problems.append({
					"id": "store_cache",
					"summary": "The saved add-on store list was damaged; it will be fetched again.",
					"severity": "low",
					"fixed": True,
					"detail": entry,
				})
			except OSError:
				pass


def _checkSynth(problems):
	"""A synthesizer that cannot make sound is already dropped in favour of Android speech at
	start; the report only mentions it, so the user knows why the add-on voice is quiet."""
	try:
		import synthDriverHandler

		err = synthDriverHandler.lastError()
		if err and synthDriverHandler.getSynth() is None:
			problems.append({
				"id": "synth_silent",
				"summary": "The chosen add-on synthesizer is not making sound; Android speech is being used.",
				"severity": "low",
				"fixed": True,  # the fallback is the fix: the phone keeps talking
				"detail": err,
			})
	except Exception:
		pass


def scan(cacheDir: str = "", auto: bool = False) -> str:
	"""Runs every check, applying the safe fixes as it goes. Returns a JSON report:
	{"healthy", "problems": [{"id", "summary", "severity", "fixed", "detail"}],
	"fixedCount", "unfixed", "auto", "at"}. Never raises: the screen reader must not stop
	because its doctor tripped over its own stethoscope."""
	problems = []
	try:
		_checkStateFile(problems)
		_checkStateSync(problems)
		_checkFailedAddons(problems)
		_checkEnabledNotRunning(problems)
		_checkSettingsFile(problems)
		_checkStoreCache(cacheDir, problems)
		_checkSynth(problems)
	except Exception:
		log.error("The self-repair scanner itself had a problem", exc_info=True)
		problems.append({
			"id": "scanner_error",
			"summary": "The scan could not finish; Nvidiator keeps running as it is.",
			"severity": "low",
			"fixed": False,
			"detail": "",
		})
	unfixed = sum(1 for p in problems if not p.get("fixed"))
	fixedCount = sum(1 for p in problems if p.get("fixed"))
	report = {
		"healthy": unfixed == 0,
		"problems": problems,
		"fixedCount": fixedCount,
		"unfixed": unfixed,
		"auto": bool(auto),
		"at": time.strftime("%Y-%m-%d %H:%M:%S"),
	}
	return json.dumps(report)
