# Nvidiator Android: a small stand-in for NVDA's config package.
# Part of Nvidiator Android, an unofficial port of NVDA (NonVisual Desktop Access)
# to Android. Not affiliated with NV Access.
# This file is covered by the GNU General Public License, version 2.
# NVDA's real config package uses configobj and a profile system that is tied to Windows paths.
# Android keeps its settings in SharedPreferences, so the Java side pushes the values NVDA's
# modules read into this nested dict, using NVDA's own section and key names.


class _Action:
	"""Minimal stand-in for extensionPoints.Action."""

	def __init__(self):
		self._handlers = []

	def register(self, handler):
		if handler not in self._handlers:
			self._handlers.append(handler)

	def unregister(self, handler):
		if handler in self._handlers:
			self._handlers.remove(handler)

	def notify(self, **kwargs):
		for h in list(self._handlers):
			h(**kwargs)


post_configProfileSwitch = _Action()
pre_configSave = _Action()
post_configSave = _Action()
pre_configReset = _Action()
post_configReset = _Action()
configProfileSwitched = _Action()

import json
import os
import re

_SPEC_DEFAULT = re.compile(r"default\s*=\s*(\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'|list\([^)]*\)|[^,)\s]+)")


def _unquote(text):
	text = text.strip()
	if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
		return text[1:-1]
	return text


def specDefault(spec):
	"""The default value in an NVDA config spec string such as "boolean(default=True)",
	"integer(default=5, min=0)" or "string(default='abc')". None when the spec has no default."""
	spec = str(spec)
	kind = spec.split("(", 1)[0].strip()
	m = _SPEC_DEFAULT.search(spec)
	if not m:
		return [] if kind in ("list", "int_list", "force_list") else None
	raw = m.group(1)
	if raw.startswith("list("):
		return [_unquote(x) for x in raw[5:-1].split(",") if x.strip()]
	if raw == "None":
		return None
	if kind == "boolean":
		return raw.strip().lower() in ("true", "1", "yes", "on")
	try:
		if kind == "integer":
			return int(raw)
		if kind == "float":
			return float(raw)
	except ValueError:
		pass
	return _unquote(raw)


import copy
import threading

#: Autosave plumbing. NVDA saves its configuration when it exits. Nvidiator never "exits"
#: like that - Android just stops the service - so every change an add-on makes is noticed
#: here and written to disk a moment later (and again on pause and shutdown).
_state = {"quiet": 0, "dirty": None}


class _quiet:
	"""Changes made inside this block are Nvidiator's own bookkeeping, not the add-on's."""

	def __enter__(self):
		_state["quiet"] += 1
		return self

	def __exit__(self, *exc):
		_state["quiet"] -= 1
		return False


def _changed():
	if _state["quiet"] <= 0 and _state["dirty"] is not None:
		try:
			_state["dirty"]()
		except Exception:
			pass


def _applySpec(sec, spec, key=""):
	"""Fills the spec's defaults into a section (and its sub-sections) without touching
	values that are already there."""
	if not isinstance(spec, dict):
		return
	with _quiet():
		sec.spec = spec
		for k, sp in spec.items():
			if k in ("__many__", "___many___"):
				continue
			if isinstance(sp, dict):
				sub = dict.get(sec, k)
				if not isinstance(sub, Section):
					sub = Section(data=sub if isinstance(sub, dict) else None, spec=sp, name="%s.%s" % (key, k) if key else k)
					dict.__setitem__(sec, k, sub)
				_applySpec(sub, sp, "%s.%s" % (key, k) if key else k)
			elif k in sec:
				if isinstance(sp, str):
					cur_val = dict.get(sec, k)
					fixed_val = coerce(sp, cur_val)
					if fixed_val is not cur_val and fixed_val != cur_val:
						dict.__setitem__(sec, k, fixed_val)
				continue
			elif isinstance(sp, str) and specDefault(sp) is None:
				continue  # no usable default: stays a KeyError until saved
			else:
				dict.__setitem__(sec, k, specDefault(sp))


def _merge(sec, stored):
	"""Lays saved values over a section: sub-sections merge in, they never replace the
	section that carries the spec's defaults."""
	with _quiet():
		for k, v in stored.items():
			cur = dict.get(sec, k)
			if isinstance(v, dict):
				if not isinstance(cur, Section):
					cur = Section(spec=(sec.spec.get(k) if isinstance(sec.spec, dict) and isinstance(sec.spec.get(k), dict) else {}), name=k)
					dict.__setitem__(sec, k, cur)
				_merge(cur, v)
			else:
				# An empty text saved over a spec whose default is a real name (a theme or a
				# voice) is a leftover of an old failed choice: the default wins, so
				# the add-on starts instead of raising "not found" on every save.
				spec = sec.spec.get(k) if isinstance(sec.spec, dict) else None
				if isinstance(spec, str):
					v = coerce(spec, v)
				dict.__setitem__(sec, k, v)


def _bounds(spec):
	lo = hi = None
	m = re.search(r"min\s*=\s*(-?[0-9.]+)", spec)
	if m:
		lo = float(m.group(1))
	m = re.search(r"max\s*=\s*(-?[0-9.]+)", spec)
	if m:
		hi = float(m.group(1))
	return lo, hi


def _isCorruptStringForDefault(value, default):
	"""True when a string setting holds an empty/whitespace value or a leftover numeric/bool
	index ('0', '1', 'false', 'none') where the spec default is a real non-numeric name."""
	if not isinstance(default, str) or not default.strip() or default.strip().isdigit():
		return False
	if not isinstance(value, str):
		return False
	s = value.strip()
	if s == "":
		return True
	low = s.lower()
	if low in ("0", "1", "false", "true", "none", "null"):
		return True
	return False


def coerce(spec, value):
	"""NVDA's config validation: turns a stored value into the type its spec says. 2.5: the
	ROOT CAUSE of the Speech History TypeError. Saved files and some panels gave the number
	setting back as text ('500') or empty text (''), so deque(maxlen='500') and
	tones.beep('', ...) raised TypeError. Now a number setting is always a number, a yes/no
	setting always a bool, and empty or unreadable text gives the default."""
	if not isinstance(spec, str):
		return value
	kind = spec.split("(", 1)[0].strip()
	try:
		if kind in ("integer", "float"):
			if isinstance(value, bool):
				value = int(value)
			if isinstance(value, (int, float)):
				num = value
			else:
				txt = str(value).strip()
				if txt == "" or txt.lower() == "none":
					d = specDefault(spec)
					return d if d is not None else value
				num = float(txt)
			lo, hi = _bounds(spec)
			if lo is not None and num < lo:
				num = lo
			if hi is not None and num > hi:
				num = hi
			return int(num) if kind == "integer" else float(num)
		if kind == "boolean":
			if isinstance(value, bool):
				return value
			if isinstance(value, str):
				t = value.strip().lower()
				if t in ("true", "1", "yes", "on"):
					return True
				if t in ("false", "0", "no", "off"):
					return False
				d = specDefault(spec)
				return d if d is not None else value
			if isinstance(value, (int, float)):
				return bool(value)
		if kind == "string":
			# 2.7 ROOT CAUSE of "saved settings sound type for navigation not found": the add-on
			# starts with `if not role_section["soundType"]: raise ValueError(...)`. A text setting
			# that held a NUMBER (0, from an earlier run that saved a list position), a list, a
			# yes/no or only spaces was handed to it as it was, so the add-on failed to start (0 is
			# false) or looked for a theme folder that does not exist. NVDA's own validation
			# gives the default for a value that is not text; now this does too.
			d = specDefault(spec)
			if value is None or isinstance(value, (bool, int, float, list, tuple, dict, set)):
				if isinstance(value, dict):
					return value
				return d if d is not None else value
			if _isCorruptStringForDefault(value, d):
				return d
	except (ValueError, TypeError):
		d = specDefault(spec)
		return d if d is not None else value
	return value


class Section(dict):
	"""A config section. Reading a key that has not been set uses the default from the spec that
	an add-on registered (config.conf.spec["myAddon"] = {...}), as NVDA does. Nested sections
	are Sections too, and NVDA's isSet / getConfig / setConfig work on them."""

	def __init__(self, data=None, spec=None, name=""):
		super().__init__(data or {})
		self.spec = spec if spec is not None else {}
		self._name = name
		for k, v in list(self.items()):
			if isinstance(v, dict) and not isinstance(v, Section):
				self[k] = Section(data=v, spec={}, name="%s.%s" % (name, k) if name else k)

	def __getitem__(self, key):
		value = dict.__getitem__(self, key)
		sp = self.spec.get(key) if isinstance(self.spec, dict) else None
		if isinstance(sp, str):
			fixed = coerce(sp, value)
			if fixed is not value and fixed != value:
				dict.__setitem__(self, key, fixed)
				return fixed
			return fixed
		return value

	def get(self, key, default=None):
		"""A section or value, creating it from the spec when it exists there (as NVDA's
		configobj does). Unknown keys answer the default, never a KeyError."""
		try:
			return self[key]
		except KeyError:
			return default

	def isSet(self, key):
		"""True when the key is set in this section (not just a spec default), as NVDA."""
		return dict.__contains__(self, key)

	def getConfig(self, key):
		return self[key]

	def setConfig(self, key, value):
		self[key] = value

	def __setitem__(self, key, value):
		# A dict assigned in becomes a Section (configobj does this), so
		# conf["speech"]["mySynth"] = {} followed by .spec.update(...) works, as add-ons write it.
		if isinstance(value, dict) and not isinstance(value, Section):
			value = Section(data=value, spec={}, name="%s.%s" % (self._name, key) if self._name else key)
		# 2.2.1: an empty text saved over a string setting whose spec default is a real name
		# (a theme) is a failed choice, e.g. an empty list. Keep the old/default value.
		if isinstance(self.spec, dict):
			sp = self.spec.get(key)
			if isinstance(sp, str):
				if sp.lstrip().startswith("string"):
					d = specDefault(sp)
					if _isCorruptStringForDefault(value, d):
						old = dict.get(self, key)
						value = old if isinstance(old, str) and not _isCorruptStringForDefault(old, d) else d
					elif isinstance(value, (bool, int, float, list, tuple, set)) or value is None:
						value = coerce(sp, value)
				else:
					value = coerce(sp, value)
		dict.__setitem__(self, key, value)
		_changed()

	def __delitem__(self, key):
		dict.__delitem__(self, key)
		_changed()

	def pop(self, key, *default):
		r = dict.pop(self, key, *default)
		_changed()
		return r

	def clear(self):
		dict.clear(self)
		_changed()

	def setdefault(self, key, default=None):
		# dict.setdefault skips __setitem__, which would leave a plain dict in place of a Section.
		if dict.__contains__(self, key):
			return dict.__getitem__(self, key)
		try:
			return self[key]
		except KeyError:
			pass
		self[key] = default
		return dict.__getitem__(self, key)

	def update(self, *args, **kwargs):
		# Route through __setitem__, so nested dicts stay Sections after a JSON round-trip.
		for key, value in dict(*args, **kwargs).items():
			self[key] = value

	def __missing__(self, key):
		# Like NVDA: a key with no spec and no stored value is a KeyError. (An add-on that
		# wants the section anyway assigns it: conf["speech"]["mySynth"] = {} -- that
		# assignment makes a real Section, see __setitem__.)
		spec = self.spec.get(key) if hasattr(self.spec, "get") else None
		if spec is None:
			raise KeyError(key)
		if hasattr(spec, "get"):
			sec = Section(spec=spec, name=key)
			# Fill the defaults in, as NVDA's config validation does: the section reads
			# like a real one straight away (truthy, and every key answers its default).
			# A key with no default stays unset (a KeyError on read) until a real value
			# is saved, as on NVDA's fresh profile.
			_applySpec(sec, spec, key)
			with _quiet():
				self[key] = sec
			return sec
		if isinstance(spec, str) and specDefault(spec) is None:
			# A spec entry with NO default at all provides nothing to materialize. NVDA's
			# fresh profile answers KeyError until the setting exists, so the add-on's own
			# fallback applies (tesseract OCR's dpi reads exactly this way after a quoting
			# slip ate its default). A declared default - even an empty string - still
			# materializes, as NVDA's validation does.
			raise KeyError(key)
		value = specDefault(spec)
		with _quiet():
			self[key] = value
		return value


class _SpecDict(dict):
	"""config.conf.spec. The moment an add-on registers its spec, any settings already loaded
	for that add-on (an earlier run's save) gain their spec defaults, so a restart never
	answers an empty value where the add-on declared one."""

	def __init__(self, owner):
		super().__init__()
		self._owner = owner

	def __setitem__(self, key, spec):
		dict.__setitem__(self, key, spec)
		try:
			sec = dict.get(self._owner, key)
			if isinstance(sec, Section) and isinstance(spec, dict):
				_applySpec(sec, spec, key)
		except Exception:
			pass


class _Profile(dict):
	"""One configuration profile as NVDA keeps them: a dict of sections plus the
	profile's name (the default profile's name is the empty string). The default profile
	is a window onto config.conf itself, so what an add-on writes through
	config.conf.profiles[0] is the same thing it would read through config.conf."""

	def __init__(self, data=None, name="", manager=None):
		super().__init__(data or {})
		self.name = name
		self._manager = manager

	def _m(self):
		return self._manager

	def __getitem__(self, key):
		m = self._manager
		if m is not None:
			return m[key]
		return dict.__getitem__(self, key)

	def __setitem__(self, key, value):
		m = self._manager
		if m is not None:
			m[key] = value
		else:
			dict.__setitem__(self, key, value)

	def __contains__(self, key):
		m = self._manager
		if m is not None:
			try:
				m[key]
				return True
			except KeyError:
				return False
		return dict.__contains__(self, key)

	def get(self, key, default=None):
		try:
			return self[key]
		except KeyError:
			return default

	def setdefault(self, key, default=None):
		m = self._manager
		return m.setdefault(key, default) if m is not None else dict.setdefault(self, key, default)

	def update(self, *args, **kwargs):
		for k, v in dict(*args, **kwargs).items():
			self[k] = v

	def __iter__(self):
		m = self._manager
		return iter(list(m.keys())) if m is not None else dict.__iter__(self)

	def keys(self):
		m = self._manager
		return m.keys() if m is not None else dict.keys(self)

	def items(self):
		m = self._manager
		return m.items() if m is not None else dict.items(self)

	def values(self):
		m = self._manager
		return m.values() if m is not None else dict.values(self)

	def __len__(self):
		m = self._manager
		return len(m) if m is not None else dict.__len__(self)

	def __delitem__(self, key):
		m = self._manager
		if m is not None:
			del m[key]
		else:
			dict.__delitem__(self, key)

	def pop(self, key, *default):
		m = self._manager
		return m.pop(key, *default) if m is not None else dict.pop(self, key, *default)


def _jsonDefault(o):
	if isinstance(o, (set, frozenset, tuple)):
		return list(o)
	if isinstance(o, bytes):
		return o.decode("utf-8", "replace")
	if isinstance(o, os.PathLike):
		return os.fspath(o)
	if hasattr(o, "value") and isinstance(getattr(o, "value"), (int, str, float)):
		return o.value  # enums
	return str(o)


class ConfigManager(Section):
	"""config.conf. Add-on settings are kept in a small file next to the add-ons, so they survive a
	restart. Everything an add-on changes is saved by itself a moment later (NVDA's own
	"save when quitting" never happens on Android). The settings Nvidiator itself pushes in
	from Android are not written here, they live in the reader's own preferences."""

	def __init__(self, data=None):
		super().__init__(data, spec={}, name="")
		self.spec = _SpecDict(self)
		self._builtin = set((data or {}).keys())
		self._baseline = copy.deepcopy(_plain(self))
		self._pushed = set()
		self._path = None
		self._stored = {}
		self._lock = threading.RLock()
		self._lastWritten = None
		self._timer = None
		self.lastSaveError = None
		# profiles[0] is the default profile add-ons read and write (clock's installer
		# does config.conf.profiles[0]); the default profile's name is the empty string.
		self.profiles = [_Profile(name="", manager=self)]

	# -- storage ----------------------------------------------------------------------

	def setStorage(self, path):
		# The reader's own extra sections register their spec up front, so the panels
		# above always read real values.
		try:
			with _quiet():
				self._registerOwn()
		except Exception:
			pass
		self._setStoragePath(path)

	def _registerOwn(self):
		if True:
			self.spec["advanced"] = {
				"touchExplorer": "boolean(default=True)",
				"webav": "boolean(default=False)",
				"audioDucking": "boolean(default=True)",
			}
			self.spec["mouse"] = {
				"followMouse": "boolean(default=False)",
				"shapeAnnounce": "boolean(default=False)",
				"speed": "integer(default=5, min=1, max=20)",
			}
			self._baseline = copy.deepcopy(_plain(self))

	def _setStoragePath(self, path):
		self._path = path
		# v3.1: one-time clean reset of old add-on config so leftover 0/empty values from
		# earlier versions cannot override genuine add-on defaults after upgrading.
		try:
			if path:
				marker = os.path.join(os.path.dirname(path), ".migrated_v35")
				if not os.path.exists(marker):
					os.makedirs(os.path.dirname(path), exist_ok=True)
					if os.path.exists(path):
						try:
							os.replace(path, path + ".pre31.bak")
						except OSError:
							pass
					if os.path.exists(path + ".bak"):
						try:
							os.remove(path + ".bak")
						except OSError:
							pass
					with open(marker, "w", encoding="utf-8") as mf:
						mf.write("3.1\n")
		except Exception:
			pass
		stored = {}
		for candidate in (path, path + ".bak"):
			try:
				with open(candidate, encoding="utf-8") as f:
					stored = json.load(f)
				if isinstance(stored, dict):
					break
				stored = {}
			except (OSError, ValueError):
				stored = {}
		self._stored = stored
		self._lastWritten = None
		# Values an add-on saved inside one of NVDA's own sections (config.conf["audio"]
		# gets a key of its own, say) come back too. The keys Android pushes in are skipped:
		# the reader's own settings stay the boss of those.
		with _quiet():
			for name in list(self._builtin):
				saved = stored.get(name)
				cur = dict.get(self, name)
				if isinstance(saved, dict) and isinstance(cur, Section):
					_merge(cur, {k: v for k, v in saved.items() if (name, k) not in self._pushed})
		_state["dirty"] = self._markDirty
		self._startPeriodic()

	def push(self, section, key, value):
		"""The reader pushes one of its own settings in. Not an add-on change: it is never
		saved here, and it wins over anything an old file says."""
		with _quiet():
			self._pushed.add((section, key))
			self.setdefault(section, {})[key] = value

	def __missing__(self, key):
		try:
			sec = super().__missing__(key)
		except KeyError:
			stored = self._stored.get(key)
			if not isinstance(stored, dict):
				raise
			# A section saved by an earlier run: it reads back as a real section, no
			# spec needed (this is what makes add-on settings survive a restart).
			sec = Section(spec={}, name=key)
			_merge(sec, stored)
			with _quiet():
				self[key] = sec
			return sec
		stored = self._stored.get(key)
		if isinstance(stored, dict) and isinstance(sec, Section):
			_merge(sec, stored)
		return sec

	def _snapshot(self):
		"""What goes on disk: every add-on section, plus the keys add-ons added to NVDA's
		own sections or changed in them."""
		out = {}
		with self._lock:
			for k, v in list(self.items()):
				if not isinstance(v, dict):
					continue
				plain = _plain(v)
				if k in self._builtin:
					base = self._baseline.get(k, {})
					plain = {kk: vv for kk, vv in plain.items()
						if (k, kk) not in self._pushed and (kk not in base or base[kk] != vv)}
					if not plain:
						continue
				out[k] = plain
			# Sections saved earlier whose add-on has not run yet this time (disabled or
			# not loaded) keep their values instead of being wiped.
			for k, v in self._stored.items():
				if k not in out and k not in self._builtin and k not in self.keys() and isinstance(v, dict):
					out[k] = v
		return out

	def _write(self, force=False):
		if not self._path:
			return False
		with self._lock:
			out = self._snapshot()
			try:
				text = json.dumps(out, default=_jsonDefault, sort_keys=True, indent=1)
			except Exception as e:
				self.lastSaveError = "settings could not be turned into text: %s" % e
				_log("error", self.lastSaveError)
				return False
			if not force and text == self._lastWritten:
				return True
			try:
				os.makedirs(os.path.dirname(self._path), exist_ok=True)
				tmp = self._path + ".tmp"
				with open(tmp, "w", encoding="utf-8") as f:
					f.write(text)
					f.flush()
					try:
						os.fsync(f.fileno())
					except OSError:
						pass
				if os.path.exists(self._path):
					try:
						os.replace(self._path, self._path + ".bak")
					except OSError:
						pass
				os.replace(tmp, self._path)
			except OSError as e:
				# Storage may be locked (before the first unlock) or full: tell the log and
				# try again on the next change instead of losing the settings quietly.
				self.lastSaveError = str(e)
				_log("error", "Settings could not be saved: %s" % e)
				return False
			self._lastWritten = text
			self._stored = json.loads(text)
			self.lastSaveError = None
			return True

	# -- autosave ---------------------------------------------------------------------

	def _markDirty(self):
		if not self._path:
			return
		t = self._timer
		if t is not None and t.is_alive():
			return
		t = threading.Timer(1.5, self._autosave)
		t.daemon = True
		self._timer = t
		t.start()

	def _autosave(self):
		self._write()

	def _startPeriodic(self):
		# Lists and sections changed in place (conf["x"]["list"].append(...)) raise no
		# alarm, so a slow check catches those.
		if getattr(self, "_periodic", None) is not None:
			return

		def loop():
			import time
			while True:
				time.sleep(20)
				try:
					self._write()
				except Exception:
					pass

		t = threading.Thread(target=loop, name="nvidiator-config-save", daemon=True)
		self._periodic = t
		t.start()

	def flush(self):
		"""Writes right now if anything changed. Called when the service pauses or stops."""
		return self._write()

	def save(self):
		pre_configSave.notify()
		ok = self._write(force=True)
		post_configSave.notify()
		return ok

	def reset(self, factoryDefaults=False):
		pre_configReset.notify()
		post_configReset.notify()

	def disableProfileTriggers(self):
		return _NoTriggers()

	def getProfile(self, *args, **kwargs):
		return self.profiles[0]

	def isTriggerAutoProfile(self, *args, **kwargs):
		return False

	def getActiveProfile(self):
		return self.profiles[0]

	def listProfiles(self):
		return iter(())

	def getProfileTriggers(self, *args, **kwargs):
		return []

	def manualActivateProfile(self, *args, **kwargs):
		pass

	def renameProfile(self, *args, **kwargs):
		pass

	def deleteProfile(self, *args, **kwargs):
		pass

	def createProfile(self, *args, **kwargs):
		pass

	def saveProfileTriggers(self, *args, **kwargs):
		pass

	def atomicProfileSwitch(self):
		return _NoTriggers()


class _NoTriggers:
	def __enter__(self):
		return self

	def __exit__(self, *exc):
		return False


def _plain(section):
	return {str(k): (_plain(v) if isinstance(v, dict) else v) for k, v in list(section.items())}


def _log(level, msg):
	try:
		import logHandler

		getattr(logHandler.log, level)(msg)
	except Exception:
		pass


def flush():
	"""Save any pending add-on settings right now (service pause or stop)."""
	try:
		return conf.flush()
	except Exception:
		return False


def save():
	return conf.save()


def isInstalledCopy():
	return False


def isAppX():
	return False


def getUserDefaultConfigPath(useInstalledPathIfExists=False):
	import NVDAState

	return NVDAState.WritePaths.configDir


# Defaults copied from NVDA's config/configSpec.py for the keys the ported modules read.
conf = ConfigManager({
	"general": {"language": "Windows"},
	"speech": {
		"symbolLevel": 100,
		"symbolDictionaries": [],
		"includeCLDR": True,
	},
	"presentation": {
		"reportMultiSelect": False,
		"reportObjectDescriptions": True,
		"reportObjectPositionInformation": True,
		"reportTooltips": False,
		"reportHelpBalloons": True,
	},
	"documentFormatting": {
		"reportClickable": True,
		"reportLinkType": True,
		"reportLists": True,
	},
	"keyboard": {
		"speakTypedCharacters": True,
		"speakTypedWords": False,
		"keyboardLayout": "desktop",
		"multiPressTimeout": 500,
		"doubleTapTimeout": 700,
		"beepForLowercase": False,
		"emulateNumpad": False,
		"useCapsLockAsNVDAModifierKey": False,
	},
	"audio": {
		"outputDevice": "default",
		"audioDuckingMode": 0,
	},
	"braille": {"enabled": False},
	"mouse": {
		"enableMouseTracking": False,
		"audioCoordinates_enable": False,
		"audioCoordinates_minPitch": 220,
		"audioCoordinates_maxPitch": 880,
		"audioCoordinates_maxVolume": 50,
		"audioCoordinates_blurType": 0,
		"shapeShading": False,
	},
	"virtualBuffers": {"maxLineLength": 100, "browseModeTouchNavigationElements": [], "autoPassThroughOnFocusChange": True, "autoPassThroughOnCaretMove": False},
	"addonStore": {"baseServerURL": "", "showWarning": False, "automaticUpdates": "disabled"},
	"update": {"autoCheck": False, "serverURL": "https://api.nvaccess.org/nvdaUpdateCheck", "startupNotification": True, "allowUsageStats": False, "askedAllowUsageStats": True, "beta": False},
	"upgrade": {"securityAlertAccepted": False},
	"featureFlag": {"default": True},
})


class _ConfigSections:
	"""config.configSections: the registry NVDA add-ons declare their config sections
	through (placeMarkers, remote and friends call registerSection at import or install).
	Registered specs land in conf.spec, so the section answers real defaults immediately
	and a saved section gains its spec the moment it registers."""

	def __init__(self):
		self._sections = {}

	def registerSection(self, name, spec, isBaseOnly=False):
		"""Declares one add-on config section: name, its configobj-style spec and whether
		the section belongs to the base config only (isBaseOnly: it is not part of a
		named profile's saved data). The spec merges into conf.spec either way, so the
		section answers its defaults immediately. Registering twice replaces the spec."""
		self._sections[name] = {"spec": spec, "isBaseOnly": bool(isBaseOnly)}
		conf.spec[name] = spec

	def unregisterSection(self, name):
		"""An add-on was removed: its section stops being declared. Stored values stay
		on disk so reinstalling restores the user's settings."""
		self._sections.pop(name, None)

	def getSectionSpec(self, name):
		return self._sections.get(name)

	def __contains__(self, name):
		return name in self._sections

	def __iter__(self):
		return iter(self._sections)

	def __len__(self):
		return len(self._sections)


configSections = _ConfigSections()
