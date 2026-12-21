# Nvidiator Android: the parts of NVDA's synthDriverHandler that synthesizer add-ons need.
# An add-on's synthDrivers/ folder joins this package's path (addonHandler does that); the
# synthesizer chosen in Preferences > Speech speaks instead of Android's text-to-speech until
# it is changed or it fails.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
import importlib
import pkgutil
import threading

import builtins

if not hasattr(builtins, "_"):
	builtins._ = lambda s: s
from logHandler import log

_curSynth = None
_lastError = ""
_lock = threading.Lock()


class _Action:
	"""A tiny extensionPoints.Action: drivers register a handler and NVDA notifies it."""

	def __init__(self):
		self._handlers = []

	def notify(self, *args, **kwargs):
		for handler in list(self._handlers):
			try:
				handler(*args, **kwargs)
			except Exception:
				try:
					log.exception("synth notification handler failed")
				except Exception:
					pass

	def register(self, handler):
		self._handlers.append(handler)

	def unregister(self, handler):
		if handler in self._handlers:
			self._handlers.remove(handler)


#: As in NVDA: a driver declares these to receive index and done-speaking notifications.
synthIndexReached = _Action()
synthDoneSpeaking = _Action()
#: Legacy NVDA actions seven store add-ons still import: fired when the synthesizer changes,
#: and before a sequence is handed to the synthesizer.
synthChanged = _Action()
pre_synthSpeak = _Action()


class StringParameterInfo:
	"""As in NVDA's autoSettingsUtils: a named parameter with a display name."""

	def __init__(self, id, displayName=None):
		self.id = id
		self.name = id
		self.displayName = displayName or id

	def __repr__(self):
		return "%s(%r)" % (type(self).__name__, self.id)


class LanguageInfo(StringParameterInfo):
	"""Holds information for a particular language, as in NVDA."""

	def __init__(self, id):
		try:
			import languageHandler

			displayName = languageHandler.getLanguageDescription(id)
		except Exception:
			displayName = None
		super().__init__(id, displayName or id)


class VoiceInfo(StringParameterInfo):
	"""Provides information about a single synthesizer voice, as in NVDA."""

	def __init__(self, id, displayName, language=None):
		self.language = language
		super().__init__(id, displayName)


class DriverSetting(StringParameterInfo):
	"""One synthesizer setting, as NVDA's autoSettingsUtils.driverSetting.DriverSetting."""

	def __init__(self, id, displayName=None, availableInSettingsRing=False, **kwargs):
		super().__init__(id, displayName)
		self.availableInSettingsRing = availableInSettingsRing
		for key, value in kwargs.items():
			setattr(self, key, value)


class NumericDriverSetting(DriverSetting):
	def __init__(self, id, displayName=None, availableInSettingsRing=False, minVal=0, maxVal=100, minStep=1, normalStep=5, largeStep=10, **kwargs):
		super().__init__(id, displayName, availableInSettingsRing=availableInSettingsRing, minVal=minVal, maxVal=maxVal, minStep=minStep, normalStep=normalStep, largeStep=largeStep, **kwargs)


class BooleanDriverSetting(DriverSetting):
	pass


class SynthDriver:
	"""The base class NVDA synthesizer add-ons subclass. Sub-classes set name and description
	and implement speak() and cancel(); speak() receives an NVDA speech sequence and plays it
	itself (usually through nvwave)."""

	name = ""
	description = ""
	supportedCommands = frozenset()
	supportedNotifications = frozenset()

	def __init__(self):
		pass

	def speak(self, speechSequence):
		pass

	def cancel(self):
		pass

	def pause(self, switch):
		pass

	def speakCharacter(self, character):
		self.speak([character])

	@classmethod
	def check(cls):
		"""True when this synthesizer can run here, as in NVDA."""
		return True

	# Setting factories, as on the real base class. Drivers build supportedSettings with these
	# at class-body time; the settings themselves are not wired up on Android yet, but they
	# must exist or the driver dies while its class is being defined.
	@classmethod
	def LanguageSetting(cls):
		return DriverSetting("language", _("Language"))

	@classmethod
	def VoiceSetting(cls):
		return DriverSetting("voice", _("Voice"))

	@classmethod
	def VariantSetting(cls):
		return DriverSetting("variant", _("Variant"))

	@classmethod
	def RateSetting(cls, minStep=1):
		return DriverSetting("rate", _("Rate"))

	@classmethod
	def VolumeSetting(cls, minStep=1):
		return DriverSetting("volume", _("Volume"))

	@classmethod
	def PitchSetting(cls, minStep=1):
		return DriverSetting("pitch", _("Pitch"))

	@classmethod
	def InflectionSetting(cls, minStep=1):
		return DriverSetting("inflection", _("Inflection"))

	@classmethod
	def RateBoostSetting(cls):
		return DriverSetting("rateBoost", _("Rate boos&t"))

	@classmethod
	def PunctuationSilenceSetting(cls):
		return DriverSetting("punctuationSilence", _("Natural pause after punctuation"))

	@classmethod
	def UseWasapiSetting(cls):
		return DriverSetting("useWasapi", _("Use modern audio output system (WASAPI)"))

	# Settings lifecycle, as on the real base class: drivers call these through super() or
	# override them; on Android the settings dialog is drawn by the app, so they do nothing.
	def isSupported(self, name):
		return True

	def initSettings(self):
		pass

	def loadSettings(self, onlyChanged=False):
		pass

	def loadSetting(self, onlyChanged=False):
		pass

	def saveSettings(self):
		pass

	def terminate(self):
		pass


def _driverNames():
	try:
		import synthDrivers
	except ImportError:
		return []
	out = []
	for _finder, name, _isPkg in pkgutil.iter_modules(getattr(synthDrivers, "__path__", [])):
		# Drivers can be single modules or packages (Google TTS For NVDA is a package).
		if name != "__init__":
			out.append(name)
	return out


def _loadDriver(name):
	mod = importlib.import_module("synthDrivers." + name)
	cls = getattr(mod, "SynthDriver", None)
	if cls is None or not isinstance(cls, type):
		return None
	check = getattr(cls, "check", None)
	if callable(check) and not check():
		return None
	return cls


def getSynthList():
	"""[(name, description)] for every synthesizer add-on installed, as in NVDA."""
	out = []
	for name in _driverNames():
		try:
			mod = importlib.import_module("synthDrivers." + name)
			cls = getattr(mod, "SynthDriver", None)
			if cls is None or not isinstance(cls, type):
				continue
			desc = getattr(cls, "description", "") or name
			check = getattr(cls, "check", None)
			ok = True
			if callable(check):
				try:
					ok = bool(check())
				except Exception:
					ok = False
			if not ok:
				desc = f"{desc} (configure in add-on settings)"
			out.append((name, desc))
		except Exception:
			log.debug("Could not read synthesizer %s", name, exc_info=True)
	return out


def getSynth():
	"""The chosen synthesizer instance, or None for Android's text-to-speech."""
	return _curSynth


def setSynth(name):
	"""Chooses a synthesizer by name (None or "" = Android's text-to-speech). Returns True
	when the choice stuck; a synthesizer that fails check() or raises is not chosen. When it
	fails, lastError() says why, in plain words where possible."""
	global _curSynth, _lastError
	with _lock:
		_lastError = ""
		if not name:
			_curSynth = None
			return True
		try:
			cls = _loadDriver(name)
			if cls is None:
				_lastError = "The synthesizer could not be checked, so it was not chosen."
				return False
			instance = cls()
			if not _probeMakesSound(instance):
				if not _lastError:
					_lastError = "%s started but produced no sound; Android speech is being used." % name
				log.error("Synthesizer %s was not chosen: %s", name, _lastError)
				try:
					instance.terminate()
				except Exception:
					pass
				return False
			_curSynth = instance
			_lastError = ""
			try:
				synthChanged.notify(instance)
			except Exception:
				pass
			return True
		except Exception as e:
			log.error("Could not start synthesizer %s", name, exc_info=True)
			_curSynth = None
			_lastError = str(e) or type(e).__name__
			return False


def lastError():
	"""Why the last setSynth failed, for a spoken message. Empty when it worked."""
	return _lastError


def _probeMakesSound(instance):
	"""True when this synthesizer actually makes the phone produce sound. After its constructor
	succeeds, one short word is sent to it and the real audio calls (nvwave.playWaveFile,
	tones.beep, nvwave.playFile) are watched for a moment. A synthesizer whose engine cannot
	run here answers nothing, and Android speech keeps the phone talking instead."""
	try:
		from nvidiator import androidApi

		if androidApi._service is None:
			return True  # desktop tests and the console: no phone to probe, trust the driver
		before = androidApi.audioOutputCount()
		try:
			instance.speak(["Ready"])
		except Exception as e:
			global _lastError
			log.error("The synthesizer failed its first phrase", exc_info=True)
			_lastError = "The voice started but could not speak: %s" % (str(e) or type(e).__name__)
			return False
		import time

		deadline = time.time() + 1.6
		while time.time() < deadline:
			if androidApi.audioOutputCount() != before:
				return True
			time.sleep(0.05)
		return False
	except Exception:
		return True  # if the probe itself cannot run, trust the driver


def getSynthInstance(name):
	"""A synthesizer instance by driver name, as NVDA's getSynthInstance; None when the driver
	cannot be built here."""
	cls = _loadDriver(name)
	if cls is None:
		return None
	try:
		return cls()
	except Exception:
		log.error("Could not build synthesizer %s", name, exc_info=True)
		return None


def getSynthDriver(name):
	"""The driver class by name, as NVDA's older helper; None when it cannot be loaded."""
	return _loadDriver(name)


_getSynthDriver = getSynthDriver


def changeVoice(synth=None, voice=None):
	"""Sets a synthesizer's voice, tolerating calls with either argument missing."""
	try:
		if synth is not None and voice is not None:
			synth.voice = voice
	except Exception:
		log.debug("changeVoice failed", exc_info=True)


def initialize():
	"""NVDA calls this at start; there is nothing to prepare here."""
	return True


def findAndSetNextSynth(currentSynthName=None, *, _leftToTry=None):
	"""Finds the first synthesizer that works, skipping the one that just failed, as in NVDA
	(one name at a time). Returns True when an attempt to switch was made."""
	if _leftToTry is None:
		_leftToTry = [name for name, _desc in getSynthList() if name != currentSynthName]
		_leftToTry.reverse()  # pop() from the end takes the first in the list's order
	while _leftToTry:
		newName = _leftToTry.pop()
		log.info("Falling back to next synthDriver %s", newName)
		if setSynth(newName):
			return True
	return False


def cancel():
	synth = _curSynth
	if synth is not None:
		try:
			synth.cancel()
		except Exception:
			log.debug("Synthesizer cancel failed", exc_info=True)
