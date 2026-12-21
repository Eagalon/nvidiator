# Nvidiator Android: speech dictionary handler. processText() runs in the speech path.
from . import definitions, types
from .types import DictionaryType, EntryType, SpeechDict, SpeechDictEntry  # noqa: F401
from .definitions import getDictionaryDefinition  # noqa: F401

dictionaries = {d.type.value: d.dictionary for d in definitions.getDictionaryDefinitions()}
dictionaries["temp"] = getDictionaryDefinition(DictionaryType.TEMP).dictionary
speechDictsPath = ""


def hasEntries():
	return any(len(d) for d in dictionaries.values())


def processText(text, *args, **kwargs):
	"""Applies the temporary, voice, default and built-in dictionaries, in NVDA's order."""
	if not text:
		return text
	for key in ("temp", "voice", "default", "builtin"):
		d = dictionaries.get(key)
		if d:
			text = d.sub(text)
	return text


def initialize():
	return None


def loadVoiceDict(synth=None):
	return None


def handlePostConfigProfileSwitch(*a, **k):
	return None


# --- 2.6: the user's own dictionary (Settings > Speech dictionary) ----------------------------
import json as _json
import os as _os

_userFile = ""


def _file():
	global _userFile
	if not _userFile:
		try:
			import addonHandler

			_userFile = _os.path.join(addonHandler._addonsDir, ".userdict.json")
		except Exception:
			return ""
	return _userFile


def loadUserDict():
	"""Reads the user's saved entries into the default dictionary."""
	dictionaries["default"].clear()
	try:
		with open(_file(), encoding="utf-8") as f:
			for e in _json.load(f):
				dictionaries["default"].append(SpeechDictEntry(e["pattern"], e["replacement"], e.get("comment", ""),
					e.get("caseSensitive", False), EntryType(e.get("type", int(EntryType.ANYWHERE)))))
	except Exception:
		pass


def _saveUserDict():
	data = [{"pattern": e.pattern, "replacement": e.replacement, "comment": e.comment,
		"caseSensitive": e.caseSensitive, "type": int(e.type)} for e in dictionaries["default"]]
	with open(_file(), "w", encoding="utf-8") as f:
		_json.dump(data, f)


def userEntries():
	return [{"pattern": e.pattern, "replacement": e.replacement} for e in dictionaries["default"]]


def addUserEntry(pattern, replacement, wholeWord=False, caseSensitive=False):
	"""Adds a plain-text entry (not a regular expression). Returns "" or the reason it failed."""
	import re

	pattern = str(pattern).strip()
	if not pattern:
		return "Type the word to replace."
	try:
		entry = SpeechDictEntry(pattern, str(replacement), "", caseSensitive,
			EntryType.WORD if wholeWord else EntryType.ANYWHERE)
		entry.sub("test")
	except Exception as e:
		return "That entry cannot be used: %s" % e
	dictionaries["default"].append(entry)
	_saveUserDict()
	return ""


def removeUserEntry(index):
	try:
		del dictionaries["default"][int(index)]
		_saveUserDict()
		return True
	except Exception:
		return False
