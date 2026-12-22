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


def _checkMainConfig(problems):
	"""NVDA's own configuration (the file config.conf writes). A file that will not read means
	every change is lost; it is backed up and written again from the settings in memory."""
	try:
		import config
		path = getattr(config.conf, "_path", None)
	except Exception:
		return
	if not path or not os.path.isfile(path) or path == _settingsPath():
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
		config.conf.save()
		problems.append({"id": "config_corrupt", "severity": "high", "fixed": True,
			"summary": "The settings file was damaged, so changes were not being kept. It was written again.",
			"detail": "The old file was kept as %s.broken." % path})
	except Exception as e:
		problems.append({"id": "config_corrupt", "severity": "high", "fixed": False,
			"summary": "The settings file is damaged and could not be written again.", "detail": str(e)})


def _checkSettingsSave(problems):
	"""Settings must reach the phone's storage: a quick write test, then a save of anything
	still waiting, so a change made just before the app is closed is not lost."""
	try:
		import config
		path = getattr(config.conf, "_path", None)
	except Exception:
		return
	if not path:
		return
	folder = os.path.dirname(path)
	try:
		os.makedirs(folder, exist_ok=True)
		probe = os.path.join(folder, ".writeTest")
		with open(probe, "w") as f:
			f.write("ok")
		os.remove(probe)
	except OSError as e:
		problems.append({"id": "settings_unwritable", "severity": "high", "fixed": False,
			"summary": "Settings cannot be saved: the settings folder cannot be written.",
			"detail": "%s. Free some storage on the phone, then restart Nvidiator." % e})
		return
	err = getattr(config.conf, "lastSaveError", None)
	try:
		ok = config.conf._write(force=True)
	except Exception as e:
		ok, err = False, str(e)
	if err and ok:
		config.conf.lastSaveError = None
		problems.append({"id": "settings_pending", "severity": "medium", "fixed": True,
			"summary": "The last settings save had failed; your settings are saved now.", "detail": str(err)})
	elif not ok:
		problems.append({"id": "settings_unsaved", "severity": "high", "fixed": False,
			"summary": "Settings could not be saved.", "detail": str(getattr(config.conf, "lastSaveError", "") or err or "")})


def _checkMissingModules(problems):
	"""Add-ons that still fail because a module is missing: the module is looked up again
	(the compatibility layer may have gained it), and the report names what is missing."""
	import addonHandler
	import importlib
	import re as _re
	missing = {}
	for name, reason in list(addonHandler._failures.items()):
		m = _re.search(r"needs the (\S+) module", str(reason))
		if m:
			missing.setdefault(m.group(1), []).append(name)
	if not missing:
		return
	nowThere = []
	for mod in sorted(missing):
		try:
			importlib.invalidate_caches()
			importlib.import_module(mod)
			nowThere.append(mod)
		except Exception:
			pass
	still = sorted(m for m in missing if m not in nowThere)
	if still:
		problems.append({"id": "missing_modules", "severity": "medium", "fixed": False,
			"summary": "Some add-ons need parts Nvidiator does not have yet: %s." % ", ".join(still),
			"detail": "; ".join("%s: %s" % (m, ", ".join(missing[m])) for m in still)})


def _checkLeftovers(cacheDir, problems):
	"""Half-finished downloads, packages and temporary files fill the phone; they are removed."""
	import addonHandler
	freed = 0
	places = []
	if cacheDir:
		places.append(os.path.join(cacheDir, "addonDownloads"))
	removed = 0
	for folder in places:
		if not os.path.isdir(folder):
			continue
		for entry in os.listdir(folder):
			p = os.path.join(folder, entry)
			try:
				if time.time() - os.path.getmtime(p) < 600:
					continue  # a download may still be running
				freed += os.path.getsize(p) if os.path.isfile(p) else 0
				shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
				removed += 1
			except OSError:
				pass
	base = getattr(addonHandler, "_addonsDir", "") or ""
	if base and os.path.isdir(base):
		for entry in os.listdir(base):
			if entry.endswith((".tmp", ".pendingInstall", ".partial")):
				p = os.path.join(base, entry)
				try:
					if os.path.isdir(p):
						shutil.rmtree(p)
					else:
						freed += os.path.getsize(p)
						os.remove(p)
					removed += 1
				except OSError:
					pass
	if removed:
		problems.append({"id": "leftovers", "severity": "low", "fixed": True,
			"summary": "Removed %d leftover download or temporary file(s), %d KB." % (removed, freed // 1024),
			"detail": ""})


def _checkLogSize(problems):
	"""A very large log slows the screen reader and fills storage; it is cut to its last part."""
	try:
		import logHandler
		path = getattr(logHandler, "_logPath", None) or getattr(logHandler, "logPath", None)
	except Exception:
		return
	if not path or not os.path.isfile(path):
		return
	size = os.path.getsize(path)
	if size < 5 * 1024 * 1024:
		return
	try:
		with open(path, "rb") as f:
			f.seek(-1024 * 1024, 2)
			tail = f.read()
		with open(path, "wb") as f:
			f.write(tail)
		problems.append({"id": "log_big", "severity": "low", "fixed": True,
			"summary": "The log was %d MB; it was cut to its last 1 MB." % (size // (1024 * 1024)), "detail": ""})
	except OSError:
		pass


def scan(cacheDir: str = "", auto: bool = False) -> str:
	"""Runs every check, applying the safe fixes as it goes. Returns a JSON report:
	{"healthy", "problems": [{"id", "summary", "severity", "fixed", "detail"}],
	"fixedCount", "unfixed", "auto", "at"}. Never raises: the screen reader must not stop
	because its doctor tripped over its own stethoscope."""
	problems = []
	# Each check runs on its own (7.5): one that trips no longer stops the ones after it.
	checks = [
		("add-on state", lambda: _checkStateFile(problems)),
		("add-on list", lambda: _checkStateSync(problems)),
		("settings file", lambda: _checkSettingsFile(problems)),
		("main settings", lambda: _checkMainConfig(problems)),
		("saving settings", lambda: _checkSettingsSave(problems)),
		("failed add-ons", lambda: _checkFailedAddons(problems)),
		("add-ons not running", lambda: _checkEnabledNotRunning(problems)),
		("missing modules", lambda: _checkMissingModules(problems)),
		("store list", lambda: _checkStoreCache(cacheDir, problems)),
		("leftover files", lambda: _checkLeftovers(cacheDir, problems)),
		("log size", lambda: _checkLogSize(problems)),
		("synthesizer", lambda: _checkSynth(problems)),
	]
	for label, run in checks:
		try:
			run()
		except Exception as e:
			log.error("Problem scan: the %s check failed" % label, exc_info=True)
			problems.append({"id": "scanner_error", "severity": "low", "fixed": False,
				"summary": "The %s check could not finish." % label, "detail": str(e)})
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
