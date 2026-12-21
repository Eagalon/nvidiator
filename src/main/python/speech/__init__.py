# Nvidiator Android: the parts of NVDA's speech package add-ons use most, speaking through the
# Android service. speak() runs NVDA's speech extension points (pre_speech, filter_speechSequence)
# and plays the wave and beep commands in a sequence, so speech and sound add-ons can work.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
from nvidiator import androidApi as _a

from . import commands, extensions  # noqa: F401
from .commands import BeepCommand, WaveFileCommand, BaseCallbackCommand  # noqa: F401
from . import speech as _speechModule  # noqa: F401 - at the very end, after speak() exists


import enum as _enum


class SpeechMode(_enum.IntEnum):
	"""NVDA 2025's speech modes. An IntEnum, so the old plain numbers (0, 1, 2) still compare
	equal and can still be passed in: SpeechMode.talk == 2 is True."""
	off = 0
	beeps = 1
	talk = 2
	onDemand = 3

	@property
	def displayString(self):
		return {0: "off", 1: "beeps", 2: "talk", 3: "on-demand"}[int(self)]

	@classmethod
	def _missing_(cls, value):
		if isinstance(value, str):
			v = value.strip().lower().replace("-", "").replace("_", "").replace(" ", "")
			for m in cls:
				if m.name.lower() == v:
					return m
		return None


class Spri:
	NORMAL = 0
	NEXT = 1
	NOW = 2


_NAMES = {SpeechMode.off: "off", SpeechMode.beeps: "beeps", SpeechMode.talk: "talk", SpeechMode.onDemand: "talk"}
_onDemand = False


def toSpeechMode(value):
	"""Any of the enum, an old number or a name, as a SpeechMode. Raises ValueError when unknown."""
	if isinstance(value, SpeechState):
		return value.speechMode
	if isinstance(value, SpeechMode):
		return value
	if isinstance(value, bool):
		raise ValueError(value)
	return SpeechMode(value)


class SpeechState:
	"""NVDA 2025's speech.getState() answer: beenCanceled, isPaused, speechMode. It also still
	compares equal to a SpeechMode or its old number, and converts to int, so code that
	treated the answer as the mode keeps working."""

	def __init__(self, speechMode, beenCanceled=False, isPaused=False):
		self.speechMode = speechMode
		self.beenCanceled = beenCanceled
		self.isPaused = isPaused

	def __eq__(self, other):
		if isinstance(other, SpeechState):
			return self.speechMode == other.speechMode
		try:
			return self.speechMode == other
		except Exception:
			return False

	def __hash__(self):
		return hash(self.speechMode)

	def __int__(self):
		return int(self.speechMode)

	__index__ = __int__

	def __repr__(self):
		return "SpeechState(speechMode=%r)" % (self.speechMode,)


def _mode():
	try:
		if _onDemand:
			return SpeechMode.onDemand
		name = str(_a.speech.getState())
		return SpeechMode(name) if name else SpeechMode.talk
	except Exception:
		return SpeechMode.talk


def getState():
	"""The current speech state; .speechMode is the SpeechMode."""
	return SpeechState(_mode())


def setSpeechMode(newMode):
	"""Sets the speech mode. Accepts the enum, an old number or a name. On-demand speaks only
	when asked, which here works like talk for the reader's own messages."""
	global _onDemand
	mode = toSpeechMode(newMode)
	_onDemand = mode == SpeechMode.onDemand
	try:
		_a.setPref("speechMode", _NAMES[mode])
	except Exception:
		pass
	return mode


setState = setSpeechMode


def __getattr__(name):
	# speech.speechMode, as NVDA 2025 add-ons read it.
	if name == "speechMode":
		return _mode()
	raise AttributeError(name)


def processSequence(seq, symbolLevel=None, priority=Spri.NORMAL):
	"""Runs NVDA's pre_speech and filter_speechSequence on a sequence. Returns the new sequence."""
	seq = list(seq)
	extensions.pre_speech.notify(speechSequence=seq, symbolLevel=symbolLevel, priority=priority)
	return list(extensions.filter_speechSequence.apply(seq))


def _addonSynth():
	"""The chosen add-on synthesizer, or None for Android's text-to-speech."""
	try:
		import synthDriverHandler

		return synthDriverHandler.getSynth()
	except Exception:
		return None


def playSequence(seq, interrupt=False):
	"""Speaks the text in a sequence and plays its wave and beep commands, in order.
	When an add-on synthesizer is chosen, it speaks the whole sequence itself."""
	synth = _addonSynth()
	if synth is not None:
		try:
			from synthDriverHandler import pre_synthSpeak

			pre_synthSpeak.notify(seq)
		except Exception:
			pass
		try:
			synth.speak(seq)
			return
		except Exception:
			try:
				from logHandler import log

				log.error("Add-on synthesizer failed; using Android speech", exc_info=True)
			except Exception:
				pass
	text = []

	def flush():
		nonlocal interrupt
		if text:
			_a._speak(" ".join(text), interrupt)
			text.clear()
			interrupt = False

	for item in seq:
		if isinstance(item, str):
			if item.strip():
				text.append(item)
		elif isinstance(item, WaveFileCommand):
			flush()
			import nvwave

			nvwave.playWaveFile(item.fileName, isSpeechWaveFileCommand=True)
		elif isinstance(item, BeepCommand):
			flush()
			import tones

			tones.beep(item.hz, item.length, item.left, item.right)
		elif isinstance(item, BaseCallbackCommand):
			# NVDA runs the callback when speech reaches it; add-ons' own synchronous
			# commands (Advanced Audio Themes' beeps and waves) ride in this way. One
			# broken callback must not stop the rest of the speech.
			flush()
			try:
				item.run()
			except Exception:
				pass
	flush()


def speak(speechSequence, symbolLevel=None, priority=None, *args, **kwargs):
	"""NVDA's speech.speak. It hands over to speech.speech.speak as it is now, so an add-on that
	replaced or wrapped either one is honoured."""
	return _speechModule.speak(speechSequence, symbolLevel, priority, *args, **kwargs)


_originalPkgSpeak = speak


def getCurrentLanguage():
	"""The language speech is processing, as NVDA's speech.getCurrentLanguage."""
	try:
		import languageHandler

		return languageHandler.getLanguage()
	except Exception:
		return "en"


def processText(language, text, symbolLevel):
	"""Runs symbol processing on text, as NVDA's speech.processText. phoneticPunctuation
	and friends call this to know what a character really says."""
	try:
		import characterProcessing

		locale = languageHandler.getLanguage() if language in (None, "") else language
		return characterProcessing.processText(locale, str(text or ""), symbolLevel)
	except Exception:
		return str(text or "")


def isBlank(text):
	"""True when a sequence item carries no speakable text, as NVDA's speech.isBlank."""
	return not str(text or "").strip()


def speakMessage(text, *args, **kwargs):
	speak([text])


def speakText(text, *args, **kwargs):
	speak([text])


def speakSpelling(text, *args, **kwargs):
	_a.speech.speakSpelling(text)


def cancelSpeech():
	extensions.pre_speechCanceled.notify()
	synth = _addonSynth()
	if synth is not None:
		try:
			synth.cancel()
		except Exception:
			pass
	_a.speech.cancelSpeech()
	try:
		import nvwave

		nvwave.cancelSpeechWaves()
	except Exception:
		pass
	extensions.speechCanceled.notify()


def pauseSpeech(switch):
	extensions.post_speechPaused.notify(switch=switch)

from . import manager  # noqa: F401
