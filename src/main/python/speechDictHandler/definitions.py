from .types import DictionaryType, SpeechDict


class DictionaryDefinition:
	def __init__(self, type, displayName="", dictionary=None):
		self.type = type
		self.displayName = displayName
		self.dictionary = dictionary if dictionary is not None else SpeechDict()


_defs = {t: DictionaryDefinition(t, t.value) for t in DictionaryType}


def getDictionaryDefinition(type):
	return _defs[DictionaryType(type)]


def getDictionaryDefinitions():
	return list(_defs.values())
