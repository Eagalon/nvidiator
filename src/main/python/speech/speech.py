# Nvidiator Android: NVDA's speech.speech module. Add-ons (phonetic punctuation and friends)
# monkey-patch speech.speech.speak itself, so it lives here as a real callable that runs the
# speech pipeline, and everything spoken goes through it.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.

import json

import logHandler
from nvidiator import androidApi

log = logHandler.log


def _pkg():
	import speech as p

	return p


# NVDA 2025's speech modes live in speech.speech too. Add-ons read and set them from here.
def getState():
	return _pkg().getState()


def setSpeechMode(newMode):
	return _pkg().setSpeechMode(newMode)



#: The registered pre-speech filters: each takes the sequence and may return a new one.
_speechFilters = []



def registerSpeechFilter(handler):
	"""Adds a filter that rewrites every speech sequence before it is spoken."""
	if callable(handler) and handler not in _speechFilters:
		_speechFilters.append(handler)


def unregisterSpeechFilter(handler):
	try:
		_speechFilters.remove(handler)
	except ValueError:
		pass


import threading as _threading

_capture = _threading.local()


def speak(speechSequence, symbolLevel=None, priority=None, *args, **kwargs):
	"""Speaks a sequence of strings and SpeechCommands, as NVDA's speech.speech.speak does.
	It runs pre_speech and filter_speechSequence, speaks, then runs post_speech. Add-ons that
	replaced this function in NVDA (phonetic punctuation) wrap it the same way here, and the
	reader's own messages go through whatever function is installed now."""
	seq = list(speechSequence or [])
	if isinstance(speechSequence, str):
		seq = [speechSequence]
	for f in list(_speechFilters):
		try:
			out = f(seq)
			if out is not None:
				seq = list(out)
		except Exception:
			log.error("A speech filter failed", exc_info=True)
	import speech as _pkg

	if symbolLevel is None:
		try:
			import config

			symbolLevel = config.conf["speech"]["symbolLevel"]
		except Exception:
			symbolLevel = None
	try:
		seq = _pkg.processSequence(seq, symbolLevel=symbolLevel, priority=priority)
	except Exception:
		log.error("speech extension points failed", exc_info=True)
	interrupt = bool(kwargs.get("interrupt", False)) or priority == _pkg.Spri.NOW
	sink = getattr(_capture, "out", None)
	try:
		if sink is not None:
			# The reader is speaking its own message: hand the finished sequence back to it.
			sink.extend(seq)
		else:
			_pkg.playSequence(seq, interrupt=interrupt)
	except Exception:
		log.error("playSequence failed", exc_info=True)
		try:
			text = " ".join(s for s in seq if isinstance(s, str))
			if text.strip():
				androidApi._speak(text, interrupt)
		except Exception:
			pass
	try:
		from speech import extensions

		extensions.post_speech.notify(speechSequence=seq)
	except Exception:
		pass


_originalSpeak = speak


def runThroughSpeak(seq):
	"""Sends a sequence through speech.speak as add-ons see it (including their wraps and
	replacements) without speaking it, and returns what would have been spoken."""
	import speech as _pkg

	prev = getattr(_capture, "out", None)
	_capture.out = []
	try:
		_pkg.speak(list(seq))
		return list(_capture.out)
	finally:
		_capture.out = prev


def isPatched():
	import speech as _pkg

	return speak is not _originalSpeak or _pkg.speak is not _pkg._originalPkgSpeak


def speakWithoutPauses(speechSequence, interrupt=False):
	"""NVDA's speak without pauses: plays the sequence as one utterance."""
	if speechSequence is None:
		return
	if isinstance(speechSequence, str):
		speechSequence = [speechSequence]
	speak(list(speechSequence), interrupt=interrupt)


def getCurrentLanguage():
	try:
		import languageHandler

		return languageHandler.getLanguage()
	except Exception:
		return "en"


def __getattr__(name):
	"""Anything else NVDA's speech.speech exposes answers something harmless."""
	if name.startswith("__") and name.endswith("__"):
		raise AttributeError(name)
	if name == "SpeechMode":
		return _pkg().SpeechMode
	if name == "speechMode":
		return _pkg().getState().speechMode
	return None

def getPropertiesSpeech(propertyValues=None, **kw):
	"""The screen reader text for an object's properties (name, role, states...), like NVDA's
	speech.getPropertiesSpeech. Add-ons (nav sounds) wrap this to mix their sounds into object
	speech, so it must exist with NVDA's name and shape. propertyValues may be a dict or the
	values may come as keyword arguments."""
	if propertyValues is None:
		propertyValues = kw
	elif not isinstance(propertyValues, dict):
		propertyValues = dict(kw)
	out = []
	name = propertyValues.get("name")
	if name:
		out.append(str(name))
	role = propertyValues.get("role")
	if role is not None:
		try:
			import controlTypes

			if isinstance(role, controlTypes.Role):
				out.append(propertyValues.get("roleText") or role.displayString)
			else:
				out.append(str(role))
		except Exception:
			out.append(str(role))
	elif propertyValues.get("roleText"):
		out.append(str(propertyValues["roleText"]))
	states = propertyValues.get("states") or ()
	try:
		import controlTypes

		reason = propertyValues.get("reason")
		for state in sorted(states):
			try:
				if state == controlTypes.State.FOCUSED and reason is not None:
					continue
				display = state.displayString
				if display:
					out.append(display)
			except Exception:
				continue
	except Exception:
		pass
	desc = propertyValues.get("description")
	if desc:
		out.append(str(desc))
	pos = propertyValues.get("positionInfo") or {}
	level = pos.get("level") if isinstance(pos, dict) else None
	if level:
		out.append("%d %s" % (level, propertyValues.get("levelName", "level")))
	shortcut = propertyValues.get("keyboardShortcut")
	if shortcut:
		out.append(str(shortcut))
	return out


def getObjectPropertiesSpeech(propertyValues=None, **kw):
	"""NVDA's name for the properties speech of one object."""
	return getPropertiesSpeech(propertyValues, **kw)
