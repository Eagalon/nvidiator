# Nvidiator Android: add-on support, modelled on NVDA's addonHandler.
# An NVDA add-on package (.nvda-addon) is a zip with a manifest.ini. Nvidiator installs it into
# its own add-ons folder and loads the add-on's globalPlugins in Python, with stand-ins for the NVDA
# modules add-ons import most (api, ui, speech, tones, nvwave, scriptHandler, inputCore,
# globalPluginHandler, addonHandler, config, logHandler). App modules, synth drivers, braille
# display drivers and vision providers are Windows-specific and are not loaded.
# An add-on whose plugin fails to load is turned off, and the reason is kept so it can be shown
# in plain words. Nothing an add-on does can take over the volume keys: those never reach Python.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.

import gettext
import importlib
import inspect
import json
import os
import time
import pkgutil
import re
import shutil
import sys
import traceback
import types
import zipfile

from logHandler import log
from nvidiator import compat

BUNDLE_EXTENSION = "nvda-addon"
MANIFEST_FILENAME = "manifest.ini"

#: Where add-ons are installed. Set by initialize(); the Java side passes the app's files folder.
_addonsDir = None
_stateFile = None
#: name -> Addon, for every installed add-on
_installed = {}
#: name -> list of plugin instances, for every running add-on
_running = {}
#: name -> plain-language reason the add-on was turned off
_failures = {}
#: Commands that raised since the add-ons were loaded, and what they said. Kept in memory only:
#: a failure here says one command is broken, not that the add-on is, and a reload forgets it.
_scriptFailures = {}
#: add-ons changed since the last load, so a restart is needed
_pendingRestart = False
_state = {"disabled": []}


class AddonError(Exception):
	"""An add-on package that cannot be installed."""


# --- manifest ----------------------------------------------------------------------------

_KEY_RE = re.compile(r"^\s*([A-Za-z_][\w]*)\s*=\s*(.*)$")


def parseManifest(text: str) -> dict:
	"""Reads the top-level keys of an NVDA manifest.ini (a configobj file): plain values,
	"quoted" values and \"\"\"triple quoted\"\"\" multi-line values. Sections such as
	[translations] are skipped."""
	out = {}
	lines = text.replace("\r\n", "\n").split("\n")
	i = 0
	while i < len(lines):
		line = lines[i]
		i += 1
		if line.strip().startswith("["):
			break
		m = _KEY_RE.match(line)
		if not m:
			continue
		key, value = m.group(1), m.group(2).strip()
		for q in ('"""', "'''"):
			if value.startswith(q):
				body = value[3:]
				while q not in body and i < len(lines):
					body += "\n" + lines[i]
					i += 1
				value = body.split(q)[0]
				break
		else:
			if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
				value = value[1:-1]
			else:
				value = value.split(" #")[0].strip()
		out[key] = value
	return out


def _readManifest(path: str) -> dict:
	with open(path, encoding="utf-8-sig") as f:
		return parseManifest(f.read())


# --- Addon -------------------------------------------------------------------------------


class Addon:
	"""One installed add-on, with NVDA's attribute names."""

	def __init__(self, path: str):
		self.path = path
		self.manifest = _readManifest(os.path.join(path, MANIFEST_FILENAME))
		self.name = self.manifest.get("name") or os.path.basename(path)
		self.version = self.manifest.get("version", "")

	@property
	def isDisabled(self) -> bool:
		return self.name in _state["disabled"]

	@property
	def isRunning(self) -> bool:
		return self.name in _running

	def getTranslationsInstance(self, domain="nvda"):
		import languageHandler

		localeDir = os.path.join(self.path, "locale")
		lang = languageHandler.getLanguage()
		return gettext.translation(domain, localedir=localedir_or(localeDir), languages=[lang, lang.split("_")[0]], fallback=True)

	def _ensurePackage(self):
		"""Presents the add-on's folder as the top-level package of its own name, the
		way NVDA's loader does: rdAccess/lib/configuration.py imports as
		rdAccess.lib.configuration, so relative imports inside the add-on keep working."""
		name = self.name
		pkg = sys.modules.get(name)
		if pkg is None:
			pkg = types.ModuleType(name)
			pkg.__path__ = [self.path]
			pkg.__package__ = name
			pkg.__file__ = os.path.join(self.path, "__init__.py")
			sys.modules[name] = pkg
		return pkg

	def loadModule(self, relname: str):
		"""Imports a module that ships inside this add-on, as NVDA 2025.1 add-ons do
		(addon.loadModule("lib.configuration"))."""
		rel = relname.strip("/").replace("/", ".")
		self._ensurePackage()
		return importlib.import_module("%s.%s" % (self.name, rel))

	def getDocFilePath(self, fileName=None):
		return None

	def asDict(self) -> dict:
		m = self.manifest
		if self.name in _failures:
			status = "failed"
		elif self.isDisabled:
			status = "disabled"
		else:
			status = "enabled"
		return {
			"name": self.name,
			"summary": _labelFor(self.name, m.get("summary", self.name)),
			"version": self.version,
			"author": m.get("author", ""),
			"description": m.get("description", ""),
			"status": status,
			"running": self.isRunning,
			"failure": _failures.get(self.name, ""),
			"unsupported": compat.unsupportedFor(os.path.basename(self.path))[:6],
		}


#: Add-ons that are not expected to work on a phone yet, and the plain warning for each.
EXPERIMENTAL = {}


def _labelFor(name, summary):
	warn = EXPERIMENTAL.get(str(name).lower())
	if warn and not str(summary).startswith(warn):
		return "%s: %s" % (warn, summary)
	return summary


def localedir_or(path):
	return path if os.path.isdir(path) else None


# --- state -------------------------------------------------------------------------------


def _loadState():
	global _state
	try:
		with open(_stateFile, encoding="utf-8") as f:
			_state = json.load(f)
	except (OSError, ValueError):
		_state = {"disabled": []}
	_state.setdefault("disabled", [])


def _saveState():
	os.makedirs(_addonsDir, exist_ok=True)
	_state["failed"] = dict(_failures)
	tmp = _stateFile + ".tmp"
	with open(tmp, "w", encoding="utf-8") as f:
		json.dump(_state, f)
	os.replace(tmp, _stateFile)


def _scanInstalled():
	_cleanupRemoved()
	_installed.clear()
	if not _addonsDir or not os.path.isdir(_addonsDir):
		return
	for entry in sorted(os.listdir(_addonsDir)):
		_beat()
		path = os.path.join(_addonsDir, entry)
		if entry.startswith(".") or not os.path.isfile(os.path.join(path, MANIFEST_FILENAME)):
			continue
		try:
			addon = Addon(path)
		except Exception:
			log.error("Could not read the manifest of %s" % entry, exc_info=True)
			continue
		_installed[addon.name] = addon


# --- loading -----------------------------------------------------------------------------


def _plainReason(exc: BaseException, stopped: bool = True) -> str:
	"""A short reason a person can read, instead of a traceback. "stopped" is for an add-on that
	could not be loaded or was turned off; a command that raised says only that the command failed,
	because the add-on it belongs to is still running."""
	if isinstance(exc, ModuleNotFoundError):
		return "It needs the %s module, which Nvidiator does not have yet." % exc.name
	if isinstance(exc, ImportError):
		return "It uses a part of NVDA that Nvidiator does not have yet: %s" % exc
	if isinstance(exc, (AttributeError, NameError)):
		return "It uses a part of NVDA that Nvidiator does not have yet: %s" % exc
	return ("It stopped with an error: %s: %s" if stopped else "That command failed: %s: %s") % (
		type(exc).__name__, exc)


def _ensurePackage(name: str) -> types.ModuleType:
	pkg = sys.modules.get(name)
	if pkg is None:
		pkg = types.ModuleType(name)
		pkg.__path__ = []
		sys.modules[name] = pkg
	return pkg


def _loadAddon(addon: Addon) -> None:
	"""Imports the add-on's global plugins and starts them. Raises on any failure."""
	import globalPluginHandler

	# A synthesizer add-on has no global plugin: its driver still joins synthDrivers.
	synthDir = os.path.join(addon.path, "synthDrivers")
	if os.path.isdir(synthDir):
		try:
			import synthDrivers

			if synthDir not in synthDrivers.__path__:
				synthDrivers.__path__.append(synthDir)
		except Exception:
			log.error("Could not add %s to synthDrivers", synthDir, exc_info=True)
	pluginsDir = os.path.join(addon.path, "globalPlugins")
	if not os.path.isdir(pluginsDir):
		_running[addon.name] = []
		return
	pkg = _ensurePackage("globalPlugins")
	if pluginsDir not in pkg.__path__:
		pkg.__path__.append(pluginsDir)
	libDir = os.path.join(addon.path, "lib")
	if os.path.isdir(libDir) and libDir not in sys.path:
		sys.path.append(libDir)
	instances = []
	try:
		for _finder, modName, _isPkg in pkgutil.iter_modules([pluginsDir]):
			full = "globalPlugins." + modName
			sys.modules.pop(full, None)
			mod = importlib.import_module(full)
			cls = getattr(mod, "GlobalPlugin", None)
			if cls is None or not issubclass(cls, globalPluginHandler.GlobalPlugin):
				continue
			plugin = cls()
			instances.append(plugin)
			globalPluginHandler.runningPlugins.add(plugin)
	except BaseException:
		for plugin in instances:
			_terminatePlugin(plugin)
		raise
	_running[addon.name] = instances


def _terminatePlugin(plugin) -> None:
	import globalPluginHandler

	globalPluginHandler.runningPlugins.discard(plugin)
	try:
		plugin.terminate()
	except Exception:
		log.error("Error terminating a global plugin", exc_info=True)


#: The real bundled Python modules an add-on may import. Seeding them into sys.modules
#: before any add-on loads means `import numpy` gets the real wheel even when another add-on
#: bundles its own partial copy under the same name, so one add-on's bundled library cannot
#: poison another's imports.
_REAL_MODULE_SEEDS = (
	"numpy", "requests", "six", "typing_extensions", "lxml", "pypdf", "psutil", "simplejson",
	"yaml", "PIL", "markdown", "bs4", "html5lib", "olefile", "click", "pygments",
	"cryptography", "OpenSSL", "certifi", "idna", "urllib3", "charset_normalizer", "h2",
	"hpack", "trio", "google.protobuf",
)


def _preImportRealModules():
	for name in _REAL_MODULE_SEEDS:
		try:
			importlib.import_module(name)
		except Exception:
			log.debug("Bundled module %s is not available", name)


def initialize(addonsDir: str | None = None, locked: bool = False) -> str:
	"""Loads every enabled add-on. Returns a JSON list of the add-ons that failed and were turned
	off, each with its summary and a plain reason, so the Java side can tell the user.

	locked=True means the phone has not been unlocked since it started (direct boot). An
	add-on that fails in that state may only be missing the user's files, so it is NOT
	turned off: it is skipped for now and loads when the phone is unlocked."""
	global _addonsDir, _stateFile, _pendingRestart
	if addonsDir:
		_addonsDir = addonsDir
	if not _addonsDir:
		import NVDAState

		_addonsDir = os.path.join(NVDAState.WritePaths.configDir, "addons")
	_stateFile = os.path.join(_addonsDir, ".state.json")
	os.makedirs(_addonsDir, exist_ok=True)
	compat.setAddonsDir(_addonsDir)
	try:
		compat.install()
		import config

		config.conf.setStorage(os.path.join(_addonsDir, ".settings.json"))
		# Add-on symbol dictionaries (an add-on's manifest may declare them) and the
		# built-in symbol data must exist before an add-on imports; the service bootstrap
		# does this earlier, this covers the harness path. initialize() is guarded so a
		# second bootstrap never duplicates the definitions.
		import characterProcessing

		if not characterProcessing._symbolDictionaryDefinitions:
			characterProcessing.initialize()
	except Exception:
		log.error("Could not set up the add-on compatibility layer", exc_info=True)
	_loadState()
	_scanInstalled()
	_preImportRealModules()
	_failures.clear()
	_failures.update({k: v for k, v in _state.get("failed", {}).items() if k in _installed})
	_scriptFailures.clear()
	failedNow = []
	for addon in list(_installed.values()):
		_beat()
		if addon.isDisabled:
			continue
		try:
			_loadAddon(addon)
		except BaseException as e:  # an add-on must never stop the screen reader
			log.error("Add-on %s failed to load\n%s" % (addon.name, traceback.format_exc()))
			if locked:
				continue
			reason = _plainReason(e)
			_failures[addon.name] = reason
			if addon.name not in _state["disabled"]:
				_state["disabled"].append(addon.name)
			failedNow.append({"name": addon.name, "summary": addon.manifest.get("summary", addon.name), "reason": reason})
	if failedNow:
		_saveState()
	_pendingRestart = False
	try:
		from nvidiator import netSetup

		netSetup.watchRequests()
	except Exception:
		pass
	return json.dumps(failedNow)


def scanOnly(addonsDir: str) -> None:
	"""Reads the installed add-ons for the Add-on Store without running any of them."""
	global _addonsDir, _stateFile
	_addonsDir = addonsDir
	_stateFile = os.path.join(_addonsDir, ".state.json")
	os.makedirs(_addonsDir, exist_ok=True)
	compat.setAddonsDir(_addonsDir)
	_loadState()
	_scanInstalled()


def terminate() -> None:
	for name in list(_running):
		for plugin in _running.pop(name):
			_terminatePlugin(plugin)
	# Their Tools-menu entries and duplicate settings panels go with them.
	try:
		import gui

		gui.resetAddonToolsMenu()
	except Exception:
		pass
	try:
		import gui.settingsDialogs as _sd

		seen, keep = set(), []
		for c in list(_sd.NVDASettingsDialog.categoryClasses):
			if id(c) not in seen:
				seen.add(id(c))
				keep.append(c)
		_sd.NVDASettingsDialog.categoryClasses[:] = keep
	except Exception:
		pass


def _beat():
	"""Tells the watchdog Python is still working through a long job."""
	try:
		from nvidiator import androidApi

		androidApi.heartbeat()
	except Exception:
		pass


def restart() -> str:
	"""NVDA restarts itself to apply add-on changes; Nvidiator stops and reloads the add-ons."""
	terminate()
	try:
		# Panels whose code is now unloaded must not survive in the settings list.
		# terminate() let every well-behaved add-on remove its own panel; anything
		# left (a panel whose module died mid-load, so no instance existed to
		# terminate) goes now, before the stale class can be opened.
		import gui.settingsDialogs as _sdialogs

		alive = _sdialogs.NVDASettingsDialog.categoryClasses
		dead = [c for c in alive
				if getattr(c, "__module__", "").startswith("globalPlugins.")]
		for c in dead:
			try:
				alive.remove(c)
			except ValueError:
				pass
	except Exception:
		log.error("Could not clear stale settings panels", exc_info=True)
	for mod in [m for m in sys.modules if m.startswith("globalPlugins.")]:
		del sys.modules[mod]
	pkg = sys.modules.get("globalPlugins")
	if pkg is not None:
		pkg.__path__ = []
	return initialize()


# --- gestures ----------------------------------------------------------------------------


def _runScript(name: str, plugin, func, identifier: str, displayName: str = "") -> None:
	"""Runs one add-on script with an NVDA gesture. A script that raises is reported and the
	add-on keeps running, as NVDA does: only a failure while loading takes an add-on out of
	service. Commands that take no gesture (openSettings) are called without one."""
	import inspect
	import inputCore
	import scriptHandler

	gesture = inputCore.InputGesture(identifier, displayName)
	scriptHandler._noteScriptRun(func)
	try:
		try:
			params = inspect.signature(func).parameters
		except (TypeError, ValueError):
			params = None
		if params is None or any(
			p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD, p.VAR_POSITIONAL)
			for p in params.values()
		):
			func(gesture)
		else:
			func()
	except BaseException as e:
		log.error("Add-on %s script failed\n%s" % (name, traceback.format_exc()))
		reason = _plainReason(e, stopped=False)
		_scriptFailures[name] = reason
		raise AddonScriptError(name, reason) from None



def _canonGesture(ident: str) -> str:
	s = str(ident or "").strip().lower()
	if ":" not in s:
		return s
	prefix, rest = s.split(":", 1)
	if prefix == "kb(desktop)" or prefix == "kb(laptop)":
		prefix = "kb"
	parts = [p.strip() for p in rest.split("+") if p.strip()]
	if len(parts) <= 1:
		return f"{prefix}:{rest}"
	mods = []
	main = parts[-1]
	mod_map = {"ctrl": "control", "win": "windows", "meta": "windows"}
	for p in parts[:-1]:
		mods.append(mod_map.get(p, p))
	order = {"nvda": 0, "control": 1, "shift": 2, "alt": 3, "windows": 4}
	mods = sorted(set(mods), key=lambda m: (order.get(m, 99), m))
	return f"{prefix}:{'+'.join(mods + [main])}"


def executeGesture(identifier: str, displayName: str = "") -> bool:
	"""Runs the script a running add-on binds to this gesture. Returns True when one ran.
	A script that raises is reported and the add-on keeps running, as NVDA does."""
	import inputCore

	gesture = inputCore.InputGesture(identifier, displayName)
	want_canon = _canonGesture(identifier)
	for name, plugins in list(_running.items()):
		for plugin in plugins:
			func = plugin.getScript(gesture)
			if not func:
				# Canonicalize modifier order & kb(desktop)/kb(laptop) prefixes so every keyboard shortcut matches
				try:
					gmap = getattr(plugin, "_gestureMap", {}) or {}
					for k, v in gmap.items():
						if _canonGesture(k) == want_canon:
							func = v if callable(v) else getattr(plugin, "script_" + str(v), None)
							break
				except Exception:
					pass
			if not func:
				continue
			_runScript(name, plugin, func, identifier, displayName)
			return True
	return False


class AddonScriptError(Exception):
	def __init__(self, name, reason):
		super().__init__("%s: %s" % (name, reason))
		self.addonName = name
		self.reason = reason


#: A script failure is remembered in _scriptFailures and nothing else. Turning the whole add-on
#: off over one broken command cost people every other command it offered, and Reload plugins
#: could not bring it back because the disable was written to the state file (NVIDIATOR-16).


def gestureBindings() -> str:
	"""JSON list of the gestures running add-ons bind: identifier, description, add-on summary.
	Includes the touch gestures the user assigned from the Add-ons screen."""
	out = []
	seen = set()
	for name, plugins in _running.items():
		summary = _installed[name].manifest.get("summary", name) if name in _installed else name
		for plugin in plugins:
			for ident, func in plugin._gestureMap.items():
				seen.add(ident)
				out.append({"gesture": ident, "description": (func.__doc__ or func.__name__[7:]).strip(), "addon": summary})
	for ident, target in sorted(_state.get("scriptGestures", {}).items()):
		if ident in seen:
			continue
		name = target.get("addon")
		if name not in _installed:
			continue
		summary = _installed[name].manifest.get("summary", name)
		doc = ""
		for plugin in _running.get(name, []):
			func = getattr(plugin, "script_" + target.get("script", ""), None)
			if callable(func):
				doc = (func.__doc__ or "").strip().split("\n")[0]
				break
		out.append({"gesture": ident, "description": doc or target.get("script", ""), "addon": summary,
			"name": name, "script": target.get("script", "")})
	return json.dumps(out)


# --- install, enable, disable, remove -----------------------------------------------------


def readBundle(bundlePath: str) -> dict:
	"""Reads the manifest of an add-on package without installing it.

	Tolerant on purpose: a manifest in a different text encoding, or one that is
	missing entirely (a hand-packed bundle), must not make an installable add-on
	look like an invalid file. The name falls back to the package file name."""
	try:
		with zipfile.ZipFile(bundlePath) as z:
			raw = None
			names = z.namelist()
			if MANIFEST_FILENAME in names:
				raw = z.read(MANIFEST_FILENAME)
			else:
				for candidate in names:
					if candidate.lower().endswith("manifest.ini"):
						raw = z.read(candidate)
						break
	except (OSError, zipfile.BadZipFile) as e:
		raise AddonError("Not an NVDA add-on package: %s" % e) from e
	manifest = {}
	if raw is not None:
		text = None
		for encoding in ("utf-8-sig", "utf-8", "latin-1"):
			try:
				text = raw.decode(encoding)
				break
			except UnicodeDecodeError:
				continue
		if text is None:
			text = raw.decode("utf-8", "replace")
		try:
			manifest = parseManifest(text)
		except Exception:
			manifest = {}
	name = manifest.get("name") or os.path.splitext(os.path.basename(bundlePath))[0]
	name = re.sub(r"[^\w.-]+", "_", str(name)).strip("_.-")
	# A name of ".", ".." or empty would point the install at the add-ons folder itself
	# and wipe it on the next update; fall back to the package file name instead.
	if not name or name in (".", ".."):
		name = os.path.splitext(os.path.basename(bundlePath))[0]
		name = re.sub(r"[^\w.-]+", "_", name).strip("_.-") or "addon"
	manifest["name"] = name
	return manifest


def bundleInfo(bundlePath: str) -> str:
	m = readBundle(bundlePath)
	perms = []
	try:
		with zipfile.ZipFile(bundlePath) as z:
			candidates = [n for n in z.namelist() if n.lower().endswith("manifest.ini")]
			if candidates:
				import configparser

				cp = configparser.ConfigParser()
				cp.read_string(z.read(candidates[0]).decode("utf-8", "replace"))
				if cp.has_section("permissions"):
					perms = [v.strip() for k, v in cp.items("permissions") if v and v.strip()]
	except Exception:
		perms = []
	installedVersion = None
	try:
		cur = _installed.get(m["name"])
		if cur is not None:
			installedVersion = str(cur.manifest.get("version", "")) if hasattr(cur, "manifest") else ""
	except Exception:
		installedVersion = None
	return json.dumps({"name": m["name"], "summary": m.get("summary", m["name"]), "version": m.get("version", ""), "author": m.get("author", ""), "permissions": perms, "installedVersion": installedVersion})


def installBundle(bundlePath: str) -> str:
	"""Installs (or updates) an add-on package. It runs after the next restart."""
	global _pendingRestart
	manifest = readBundle(bundlePath)
	name = manifest["name"]
	dest = os.path.join(_addonsDir, name)
	if os.path.realpath(dest) == os.path.realpath(_addonsDir):
		raise AddonError("The add-on manifest has no valid name")
	tmp = os.path.join(_addonsDir, ".installing-" + name)
	shutil.rmtree(tmp, ignore_errors=True)
	os.makedirs(tmp)
	try:
		with zipfile.ZipFile(bundlePath) as z:
			# Some add-on builders write backslash separators into the zip. Normalise them to
			# real folders, and keep every path inside the add-on folder.
			targets = []
			for info in z.infolist():
				norm = info.filename.replace("\\", "/").lstrip("/")
				target = os.path.realpath(os.path.join(tmp, norm))
				if not target.startswith(os.path.realpath(tmp) + os.sep) and target != os.path.realpath(tmp):
					raise AddonError("The package contains an unsafe path: %s" % info.filename)
				targets.append((info, norm, target))
			for info, norm, target in targets:
				if norm.endswith("/"):
					os.makedirs(target, exist_ok=True)
					continue
				os.makedirs(os.path.dirname(target), exist_ok=True)
				with z.open(info) as src, open(target, "wb") as dst:
					shutil.copyfileobj(src, dst)
	except BaseException:
		shutil.rmtree(tmp, ignore_errors=True)
		raise
	if name in _running:
		for plugin in _running.pop(name):
			_terminatePlugin(plugin)
	shutil.rmtree(dest, ignore_errors=True)
	os.replace(tmp, dest)
	if name in _state["disabled"]:
		_state["disabled"].remove(name)
	_failures.pop(name, None)
	compat.forget(name)
	_saveState()
	_scanInstalled()
	for m in (".removed-" + name,):
		try:
			os.remove(os.path.join(_addonsDir, m))
		except OSError:
			pass
	_runInstallTask(dest, "onInstall")
	_pendingRestart = True
	return name


def reloadAddon(name: str) -> str:
	"""Starts an add-on that was just installed or updated, without a restart. Returns "" when it
	runs, or the reason in simple words."""
	global _pendingRestart
	addon = _installed.get(name)
	if addon is None:
		return "The add-on is not installed."
	if name in _state["disabled"]:
		return ""
	try:
		_loadAddon(addon)
		_failures.pop(name, None)
		_saveState()
		return ""
	except BaseException as exc:
		_failures[name] = _plainReason(exc)
		_saveState()
		_pendingRestart = True
		return _failures[name]


RETIRED = ("windowsGamesRunner",)


def removeRetired() -> str:
	"""Removes the add-ons of features Nvidiator no longer has (the Windows games runner).
	Answers "removed" when one was removed, else "none"."""
	import json as _json

	done = "none"
	for name in RETIRED:
		try:
			if name in _installed or (_addonsDir and os.path.isdir(os.path.join(_addonsDir, name))):
				r = _json.loads(remove(name, True))
				if r.get("ok"):
					done = "removed"
		except Exception:
			pass
	return done


def installDefaultIfMissing(bundlePath: str) -> str:
	"""Installs a bundled default add-on once, on the first run. A marker in the add-ons folder
	remembers it, so removing the add-on later does not bring it back. Returns "installed",
	"present", "marker" or "none"."""
	global _pendingRestart
	if not _addonsDir or not bundlePath or not os.path.isfile(bundlePath):
		return "none"
	try:
		manifest = readBundle(bundlePath)
	except AddonError:
		return "none"
	name = manifest.get("name") or ""
	if not name:
		return "none"
	marker = os.path.join(_addonsDir, ".installed-" + name)
	if os.path.exists(marker) or os.path.exists(os.path.join(_addonsDir, ".removed-" + name)):
		return "marker"
	if name in _installed:
		try:
			open(marker, "w", encoding="utf-8").close()
		except OSError:
			pass
		return "present"
	try:
		installBundle(bundlePath)
	except Exception:
		return "none"
	try:
		open(marker, "w", encoding="utf-8").close()
	except OSError:
		pass
	return "installed"


def installDefaultDisabledIfMissing(bundlePath: str) -> str:
	"""Installs a bundled add-on once on the first run and leaves it turned off.

	The YouTube ad skipper ships inside the APK but clicks a button inside another app, so it is
	offered rather than imposed. The marker is the same one installDefaultIfMissing uses, so this
	happens once: a person who turns it on later keeps it on, and a person who removes it does not
	get it back. Returns "installed", "present", "marker" or "none".
	"""
	global _pendingRestart
	if not _addonsDir or not bundlePath or not os.path.isfile(bundlePath):
		return "none"
	try:
		manifest = readBundle(bundlePath)
	except AddonError:
		return "none"
	name = manifest.get("name") or ""
	if not name:
		return "none"
	marker = os.path.join(_addonsDir, ".installed-" + name)
	if os.path.exists(marker) or os.path.exists(os.path.join(_addonsDir, ".removed-" + name)):
		return "marker"
	if name in _installed:
		# Already there from an older build, which installed it enabled. Its state is the
		# person's, not ours: record the marker and leave the add-on alone.
		try:
			open(marker, "w", encoding="utf-8").close()
		except OSError:
			pass
		return "present"
	try:
		installBundle(bundlePath)
	except Exception:
		return "none"
	try:
		open(marker, "w", encoding="utf-8").close()
	except OSError:
		pass
	try:
		setEnabled(name, False)
	except Exception:
		log.error("Could not leave %s off after installing it\n%s" % (name, traceback.format_exc()))
	return "installed"


def _runInstallTask(addonPath: str, taskName: str) -> None:
	"""Runs onInstall or onUninstall from the add-on's installTasks.py, as NVDA does. A failing
	task is logged and never stops the install or the removal."""
	taskFile = os.path.join(addonPath, "installTasks.py")
	if not os.path.isfile(taskFile):
		return
	try:
		import importlib.util

		compat.install()
		modName = "installTasks_%s" % re.sub(r"\W", "_", os.path.basename(addonPath))
		spec = importlib.util.spec_from_file_location(modName, taskFile)
		mod = importlib.util.module_from_spec(spec)
		spec.loader.exec_module(mod)
		task = getattr(mod, taskName, None)
		if callable(task):
			task()
	except BaseException:  # noqa: B036 - an add-on task must never stop an install
		log.error("Add-on %s failed in %s\n%s" % (os.path.basename(addonPath), taskName, traceback.format_exc()))


def setEnabled(name: str, enabled: bool) -> None:
	global _pendingRestart
	if enabled:
		if name in _state["disabled"]:
			_state["disabled"].remove(name)
		_failures.pop(name, None)
	elif name not in _state["disabled"]:
		_state["disabled"].append(name)
	_saveState()
	_pendingRestart = True


def _deleteTree(path: str) -> bool:
	"""Deletes a folder for sure: read-only files are made writable, and a folder that still
	cannot go is renamed to a hidden name (the scanner skips it) and cleaned at the next start.
	Returns True when the folder no longer shows as an add-on."""
	if not os.path.lexists(path):
		return True

	def onError(func, p, exc):
		try:
			os.chmod(p, 0o700)
			func(p)
		except Exception:
			pass

	for _ in range(3):
		shutil.rmtree(path, onerror=onError)
		if not os.path.lexists(path):
			return True
	try:
		os.replace(path, os.path.join(os.path.dirname(path), ".removing-%s-%d" % (os.path.basename(path), int(time.time()))))
		return True
	except Exception:
		return False


def _cleanupRemoved() -> None:
	"""Deletes folders an earlier removal could not delete."""
	try:
		for entry in os.listdir(_addonsDir):
			if entry.startswith(".removing-") or entry.startswith(".installing-"):
				shutil.rmtree(os.path.join(_addonsDir, entry), ignore_errors=True)
	except Exception:
		pass


def _otherStorageCopies(name: str):
	"""The same add-on folder in the other Android storage area (normal and device-protected),
	because Nvidiator once moved files between them."""
	out = []
	d = os.path.realpath(_addonsDir)
	for a, b in (("/user_de/", "/user/"), ("/user/", "/user_de/")):
		if a in d:
			out.append(os.path.join(d.replace(a, b, 1), name))
	return out


def remove(name: str, deleteSettings: bool = False) -> str:
	"""Removes an add-on right away: unloads it, runs its uninstall task, deletes its files
	(also the copy in the other storage area), and, when asked, its settings. A marker keeps a
	bundled add-on from being installed again at the next start. Never raises: returns JSON
	{"ok", "name", "error"} so the screen can say what happened in simple words."""
	global _pendingRestart
	errors = []
	for plugin in _running.pop(name, []):
		try:
			_terminatePlugin(plugin)
		except BaseException:
			errors.append("unload")
			log.error("Could not unload %s\n%s" % (name, traceback.format_exc()))
	path = os.path.join(_addonsDir, name)
	if not os.path.isdir(path):
		# The folder may be named differently from the manifest name.
		addon = _installed.get(name)
		if addon is not None:
			path = addon.path
	try:
		_runInstallTask(path, "onUninstall")
	except BaseException:
		pass
	try:
		compat.forget(name)
	except BaseException:
		pass
	for mod in [m for m in list(sys.modules) if m.startswith("globalPlugins.%s" % name) or m.startswith("synthDrivers.%s" % name)]:
		sys.modules.pop(mod, None)
	ok = _deleteTree(path)
	for other in _otherStorageCopies(os.path.basename(path)):
		_deleteTree(other)
	if deleteSettings:
		try:
			import config

			for sec in (name,):
				try:
					config.conf.profiles[0].pop(sec, None)
				except Exception:
					pass
			config.conf.save()
		except Exception:
			pass
		_deleteTree(os.path.join(_addonsDir, ".data-" + name))
	# Bundled add-ons: remember the user removed it, so the next start does not bring it back.
	for prefix in (".installed-", ".removed-"):
		try:
			open(os.path.join(_addonsDir, prefix + name), "w", encoding="utf-8").close()
		except OSError:
			pass
	if name in _state["disabled"]:
		_state["disabled"].remove(name)
	_failures.pop(name, None)
	_state.get("failed", {}).pop(name, None)
	_saveState()
	_scanInstalled()
	gone = name not in _installed and not os.path.isdir(path)
	if not gone:
		return json.dumps({"ok": False, "name": name, "error": "The add-on files could not be deleted. Restart the reader and try again."})
	return json.dumps({"ok": True, "name": name, "error": ""})


def isRestartPending() -> bool:
	return _pendingRestart


def listAddons() -> str:
	return json.dumps([a.asDict() for a in _installed.values()])


# --- NVDA's API for add-on code ------------------------------------------------------------


def getRunningAddons():
	return [a for a in _installed.values() if a.isRunning]


def getAvailableAddons(refresh=False, filterFunc=None):
	"""The installed add-ons as a generator, as NVDA's is (callers use next() on it)."""
	if refresh:
		_scanInstalled()
	for a in _installed.values():
		if filterFunc is None or filterFunc(a):
			yield a


def getCodeAddon(obj=None, frameDist=1):
	"""The add-on whose code called this, found from the caller's file path, as in NVDA."""
	if obj is None:
		obj = sys._getframe(frameDist)
	fileName = inspect.getfile(obj)
	dir = os.path.realpath(os.path.abspath(fileName))
	for addon in _installed.values():
		base = os.path.realpath(addon.path) + os.sep
		if dir.startswith(base):
			return addon
	raise AddonError("Code does not belong to an addon package.")


def initTranslation():
	"""Installs the calling add-on's translations as _ (and ngettext, pgettext) in its module."""
	addon = getCodeAddon(frameDist=2)
	translations = addon.getTranslationsInstance()
	callerFrame = inspect.currentframe().f_back
	callerFrame.f_globals["_"] = translations.gettext
	callerFrame.f_globals["ngettext"] = translations.ngettext
	callerFrame.f_globals["pgettext"] = translations.pgettext
	callerFrame.f_globals["npgettext"] = translations.npgettext
	del callerFrame


def runGesture(identifier: str, displayName: str = "") -> str:
	"""executeGesture for the Java side: never raises. Returns JSON with handled, and the summary
	and plain reason of an add-on that failed and was turned off. A touch gesture the user assigned
	to a script from the Add-ons screen runs that script first."""
	try:
		import inputCore

		ident = inputCore.normalizeGestureIdentifier(identifier)
		target = _state.get("scriptGestures", {}).get(ident)
		if target:
			for plugin in _running.get(target.get("addon"), []):
				scriptName = target.get("script", "")
				func = getattr(plugin, "script_" + scriptName, None)
				if not callable(func) and scriptName == "openSettings":
					func = getattr(plugin, "openSettings", None)
				if callable(func):
					_runScript(target["addon"], plugin, func, ident, displayName)
					return json.dumps({"handled": True})
		return json.dumps({"handled": executeGesture(identifier, displayName)})
	except AddonScriptError as e:
		addon = _installed.get(e.addonName)
		summary = addon.manifest.get("summary", e.addonName) if addon else e.addonName
		return json.dumps({"handled": True, "failed": summary, "reason": e.reason})
	except Exception:
		log.error("Gesture %s failed" % identifier, exc_info=True)
		return json.dumps({"handled": False})


# --- the Add-ons screen: run scripts and give them gestures --------------------------------------

def scriptList() -> str:
	"""JSON for the Add-ons screen: every installed add-on with its status and, while it runs, the
	scripts it offers - description, the gestures it already binds, and any gesture the user
	assigned so a touch gesture can run a script made for keyboard shortcuts."""
	out = []
	for name, addon in _installed.items():
		scripts = []
		for plugin in _running.get(name, []):
			found = {}
			for cls in reversed(type(plugin).__mro__):
				for attr, meth in vars(cls).items():
					if attr.startswith("script_") and callable(meth):
						found[attr[7:]] = meth
			# An add-on with its own window usually has openSettings: show it as a command too.
			openSettings = getattr(plugin, "openSettings", None)
			if callable(openSettings) and "openSettings" not in found:
				found["openSettings"] = openSettings
			bound = {}
			for ident, func in getattr(plugin, "_gestureMap", {}).items():
				bound.setdefault(getattr(func, "__name__", "")[7:], []).append(ident)
			for scriptName, meth in found.items():
				idents = sorted(bound.get(scriptName, []))
				doc = (getattr(meth, "__doc__", None) or "").strip().split("\n")[0]
				if not doc:
					doc = "Open settings" if scriptName == "openSettings" else scriptName
				scripts.append({
					"script": scriptName,
					"doc": doc,
					"gestures": idents,
					"touch": next((i for i in idents if i.startswith("ts:")), ""),
					"keyboard": next((i for i in idents if i.startswith("kb:")), ""),
				})
			assigned = {
				t.get("script"): ident
				for ident, t in _state.get("scriptGestures", {}).items()
				if t.get("addon") == name
			}
			for s in scripts:
				s["assigned"] = assigned.get(s["script"], "")
			if scripts:
				#: The first command defined is the add-on's main one; the NVDA menu, Tools runs it.
				scripts[0]["first"] = True
			scripts = _hideBulkScripts(scripts)
			scripts.sort(key=lambda s: s["doc"].casefold())
		entry = addon.asDict()
		entry["scripts"] = scripts
		out.append(entry)
	out.sort(key=lambda a: a["summary"].casefold())
	return json.dumps(out)


def _hideBulkScripts(scripts):
	"""2.5: some add-ons (Emoticons) register about a thousand commands, one per symbol. A list
	that long makes Input gestures unusable. Commands that come in big families (the same first
	word, 12 or more times) are left out of the list; the add-on still runs them. At most 40
	commands of such a family are never shown, and the first command always stays."""
	import re

	def family(sc):
		m = re.match(r"([A-Za-z]+?)(?:[_A-Z0-9]|$)", sc["script"])
		return (m.group(1) if m else sc["script"]).lower()

	counts = {}
	for sc in scripts:
		counts[family(sc)] = counts.get(family(sc), 0) + 1
	keep = [sc for sc in scripts if counts[family(sc)] < 12 or sc.get("assigned") or sc.get("first")]
	return keep if keep else scripts[:40]


def runScript(name: str, scriptName: str) -> str:
	"""Runs one add-on script from the Add-ons screen's Run button. Never raises: returns JSON
	{"ok": true}, or {"ok": false, "failed": ..., "reason": ...} when it could not run - an add-on
	whose script raises is turned off, as with a failed gesture."""
	try:
		for plugin in _running.get(name, []):
			func = getattr(plugin, "script_" + scriptName, None)
			if not callable(func) and scriptName == "openSettings":
				func = getattr(plugin, "openSettings", None)
			if not callable(func):
				continue
			idents = [
				ident
				for ident, f in getattr(plugin, "_gestureMap", {}).items()
				if getattr(f, "__name__", "") == "script_" + scriptName
			]
			_runScript(name, plugin, func, idents[0] if idents else "kb:nvda+menu", "")
			return json.dumps({"ok": True})
		return json.dumps({"ok": False, "reason": "That command is not running."})
	except AddonScriptError as e:
		addon = _installed.get(e.addonName)
		summary = addon.manifest.get("summary", e.addonName) if e.addonName in _installed else e.addonName
		return json.dumps({"ok": False, "failed": summary, "reason": e.reason})
	except Exception:
		log.error("runScript %s %s failed" % (name, scriptName), exc_info=True)
		return json.dumps({"ok": False, "reason": "The command could not be run."})


def assignScriptGesture(name: str, scriptName: str, identifier: str) -> str:
	"""Binds a touch gesture (such as ts:flickUpRight) to one add-on script, so a gesture runs an
	add-on that was written for keyboard shortcuts. One gesture runs one script; re-assigning a
	script moves its gesture. Returns JSON {"gesture": normalised}, or {"error": reason}."""
	import inputCore

	ident = inputCore.normalizeGestureIdentifier(identifier or "")
	if not ident.startswith("ts:"):
		return json.dumps({"error": "Only touch gestures can be assigned to add-on commands."})
	if name not in _installed:
		return json.dumps({"error": "That add-on is not installed."})
	mapping = {
		k: v
		for k, v in _state.get("scriptGestures", {}).items()
		if k != ident and not (v.get("addon") == name and v.get("script") == scriptName)
	}
	mapping[ident] = {"addon": name, "script": scriptName}
	_state["scriptGestures"] = mapping
	_saveState()
	return json.dumps({"gesture": ident})


def unassignScriptGesture(name: str, scriptName: str) -> str:
	"""Removes the touch gesture the user assigned to one add-on script."""
	mapping = dict(_state.get("scriptGestures", {}))
	for ident, target in list(mapping.items()):
		if target.get("addon") == name and target.get("script") == scriptName:
			del mapping[ident]
	_state["scriptGestures"] = mapping
	_saveState()
	return json.dumps({"ok": True})


# --- v0.2: events and speech hooks for add-ons ----------------------------------------------------


def wantedInfo() -> str:
	"""Which events the running add-ons handle, and whether any speech hook is registered, so the
	Java side only calls into Python when an add-on is listening."""
	try:
		import eventHandler
		import speech.extensions
		from speech import speech as _sp

		import speechDictHandler
		has_speech = bool(
			speech.extensions.hasHandlers()
			or _sp.isPatched()
			or getattr(_sp, "_speechFilters", None)
			or speechDictHandler.hasEntries()
		)
		return json.dumps({"events": eventHandler.wantedEvents(), "speech": has_speech})
	except Exception:
		log.error("wantedInfo failed", exc_info=True)
		return json.dumps({"events": [], "speech": False})


def dispatchEvent(eventName: str, nodeJson: str, extraJson: str = "") -> str:
	"""Sends one screen reader event to the add-ons' event_<name> handlers. Never raises. Returns a
	JSON list of the add-ons whose handler failed and were turned off (summary, reason)."""
	try:
		import eventHandler
		from NVDAObjects import NVDAObject

		node = json.loads(nodeJson) if nodeJson else {}
		obj = NVDAObject.fromNodeInfo(node) if node else NVDAObject()
		extra = json.loads(extraJson) if extraJson else {}
		failures = eventHandler.executeEvent(eventName, obj, **extra)
	except Exception:
		log.error("Event %s failed" % eventName, exc_info=True)
		return "[]"
	out = []
	for name, exc in failures:
		if name not in _running:
			continue
		reason = _plainReason(exc)
		_failAndDisable(name, reason)
		addon = _installed.get(name)
		out.append({"name": name, "summary": addon.manifest.get("summary", name) if addon else name, "reason": reason})
	return json.dumps(out)


def speakThrough(text: str, interrupt: bool = False) -> None:
	"""Speaks screen reader text through NVDA's speech extension points, so add-on speech filters and
	pre-speech handlers see it. If anything goes wrong, the plain text is spoken."""
	import speech
	from nvidiator import androidApi

	try:
		seq = speech.processSequence([text])
	except Exception:
		log.error("speech hooks failed", exc_info=True)
		seq = [text]
	try:
		speech.playSequence(seq, interrupt=interrupt)
	except Exception:
		log.error("speech playback failed", exc_info=True)
		androidApi._speak(text, interrupt)



def onPowerChanged(plugged: bool, percent: int = -1) -> None:
	"""Called immediately by NvidiatorService when charger connects/disconnects so battery
	add-ons like batteryChime play their chime right away instead of waiting 60 seconds."""
	for _name, plugins in list(_running.items()):
		for plugin in plugins:
			fn = getattr(plugin, "_checkChargingTransition", None)
			if callable(fn):
				try:
					# Ensure starting state is opposite if never initialized yet
					if getattr(plugin, "_wasCharging", None) is None:
						plugin._wasCharging = not bool(plugged)
					fn(bool(plugged))
				except Exception:
					pass
			if percent >= 0:
				fn2 = getattr(plugin, "_checkFullyCharged" if plugged else "_checkLevel", None)
				if callable(fn2):
					try:
						fn2(int(percent))
					except Exception:
						pass


def addonHelpJson(name: str) -> str:
	"""Reads an installed add-on's Markdown or HTML documentation for MarkdownHelpActivity."""
	try:
		addon = _installed.get(str(name))
		if addon is None:
			return json.dumps({"content": "", "isHtml": False})
		base = addon.path
		import languageHandler
		lang = (languageHandler.getLanguage() or "en").split("_")[0]
		cands = []
		docdir = os.path.join(base, "doc")
		if os.path.isdir(docdir):
			langs = sorted(os.listdir(docdir))
			order = []
			for l in (lang, "en"):
				if l in langs and l not in order:
					order.append(l)
			for l in langs:
				if l not in order:
					order.append(l)
			for l in order:
				for fname in ("readme.md", "readme.html", "readme.txt"):
					cands.append(os.path.join(docdir, l, fname))
		for fname in ("readme.md", "README.md", "readme.html", "readme.txt"):
			cands.append(os.path.join(base, fname))
		for cand in cands:
			if os.path.isfile(cand):
				with open(cand, "r", encoding="utf-8", errors="replace") as f:
					body = f.read().strip()
				if body:
					return json.dumps({"content": body, "isHtml": cand.lower().endswith(".html")})
		desc = str(addon.manifest.get("description", "") or "").strip()
		if desc:
			summary = str(addon.manifest.get("summary", name) or name)
			return json.dumps({"content": f"# {summary}\n\n{desc}", "isHtml": False})
	except Exception:
		log.error("addonHelpJson failed", exc_info=True)
	return json.dumps({"content": "", "isHtml": False})
