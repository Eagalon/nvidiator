# Nvidiator Android: NVDA's speech dictionaries, for real. Entries replace text before it is
# spoken. Not affiliated with NV Access. GPL v2.
import enum
import re


class EntryType(enum.IntEnum):
	ANYWHERE = 0
	WORD = 1
	REGEXP = 2


class DictionaryType(str, enum.Enum):
	TEMP = "temp"
	VOICE = "voice"
	DEFAULT = "default"
	BUILTIN = "builtin"


class SpeechDictEntry:
	def __init__(self, pattern, replacement, comment, caseSensitive=True, type=EntryType.ANYWHERE):
		self.pattern = pattern
		self.replacement = replacement
		self.comment = comment
		self.caseSensitive = caseSensitive
		self.type = type
		self._regex = None
		self._compile()

	def _compile(self):
		flags = 0 if self.caseSensitive else re.IGNORECASE
		pattern = self.pattern
		try:
			if self.type == EntryType.REGEXP:
				self._regex = re.compile(pattern, flags)
			elif self.type == EntryType.WORD:
				self._regex = re.compile(r"(?<!\w)" + re.escape(pattern) + r"(?!\w)", flags)
			else:
				self._regex = re.compile(re.escape(pattern), flags)
		except re.error:
			self._regex = None

	def sub(self, text):
		if self._regex is None:
			return text
		try:
			rep = self.replacement
			if self.type == EntryType.REGEXP:
				return self._regex.sub(rep, text)
			return self._regex.sub(lambda m: rep, text)
		except Exception:
			return text

	def __eq__(self, other):
		return isinstance(other, SpeechDictEntry) and (self.pattern, self.replacement, self.comment,
			self.caseSensitive, self.type) == (other.pattern, other.replacement, other.comment,
			other.caseSensitive, other.type)

	def __hash__(self):
		return hash((self.pattern, self.replacement, self.type))

	def __repr__(self):
		return "SpeechDictEntry(%r, %r)" % (self.pattern, self.replacement)


class SpeechDict(list):
	fileName = None

	def load(self, fileName):
		"""Reads NVDA's .dic file format: pattern, replacement, comment, case, type per line."""
		self.fileName = fileName
		del self[:]
		try:
			with open(fileName, "r", encoding="utf-8") as f:
				lines = f.read().splitlines()
		except Exception:
			return
		for line in lines:
			if not line.strip() or line.startswith("#"):
				continue
			parts = line.rstrip("\r\n").split("\t")
			if len(parts) < 4:
				continue
			try:
				pattern, rep = parts[0], parts[1]
				comment = parts[2] if len(parts) > 4 else ""
				case = parts[-2 if len(parts) > 4 else 2] == "1"
				typ = int(parts[-1])
				self.append(SpeechDictEntry(pattern, rep, comment, case, EntryType(typ)))
			except Exception:
				continue

	def save(self, fileName=None):
		fileName = fileName or self.fileName
		if not fileName:
			return
		import os

		os.makedirs(os.path.dirname(fileName) or ".", exist_ok=True)
		with open(fileName, "w", encoding="utf-8") as f:
			for e in self:
				f.write("%s\t%s\t%s\t%d\t%d\n" % (e.pattern, e.replacement, e.comment, int(e.caseSensitive), int(e.type)))

	def sub(self, text):
		for e in self:
			text = e.sub(text)
		return text

	def extend(self, items):
		for i in items:
			if i not in self:
				self.append(i)
