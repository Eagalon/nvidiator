# Nvidiator Android: NVDA's textInfos module, enough for add-ons. A TextInfo walks the text
# of one object; Android objects are snapshots whose text is the item's own label, so a
# TextInfo here spans exactly that text.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.


class positions:
	"""The special positions NVDA's textInfos uses. Each is a plain marker object."""

	class _Marker:
		def __init__(self, name):
			self.name = name

		def __repr__(self):
			return "textInfos.positions.%s" % self.name


POSITION_FIRST = positions._Marker("FIRST")
POSITION_LAST = positions._Marker("LAST")
POSITION_CARET = positions._Marker("CARET")
POSITION_SELECTION = positions._Marker("SELECTION")
POSITION_ALL = positions._Marker("ALL")

#: The units a TextInfo can move by.
UNIT_CHARACTER = "character"
UNIT_WORD = "word"
UNIT_LINE = "line"
UNIT_SENTENCE = "sentence"
UNIT_PARAGRAPH = "paragraph"
UNIT_PAGE = "page"
UNIT_READING_UNIT = "readingUnit"
UNIT_STORY = "story"

OFFTEXTSTYLECHANGE = -4


class FormatConfig:
	"""The reporting options a TextInfo reads text with. All fields are off; add-ons set
	what they need and the fields simply exist."""

	def __init__(self, **kwargs):
		for key, val in (
			("reportFontName", False), ("reportFontSize", False), ("reportFontAttributes", False),
			("reportColor", False), ("reportSpellingErrors", False), ("reportLinks", False),
			("reportStyle", False), ("reportPages", False), ("reportNumbers", False),
			("reportLineSpacing", False), ("reportTables", False), ("reportTableHeaders", False),
			("reportBlockQuotes", False), ("reportComments", False), ("reportRevisions", False),
			("reportHighlight", False), ("reportEditable", False), ("detectFormattingAfterCursor", False),
		):
			setattr(self, key, kwargs.get(key, val))

	def copy(self):
		out = FormatConfig()
		out.__dict__.update(self.__dict__)
		return out


class TextInfo:
	"""The base class NVDA's textInfos.TextInfo. One instance covers the text of one object;
	Android's objects are snapshots, so the text never changes under a TextInfo."""

	def __init__(self, obj, position=None):
		self.obj = obj
		self._text = getattr(obj, "name", "") or ""
		if getattr(obj, "value", None):
			self._text = (self._text + " " + str(obj.value)).strip()
		self._start = 0
		self._end = len(self._text)
		if position is POSITION_ALL or position is None:
			pass
		elif isinstance(position, str):
			self._start = self._end = self._text.find(position)
			if self._start < 0:
				self._start = self._end = 0

	# --- the text itself ----------------------------------------------------------------------

	def getText(self):
		return self._text[self._start:self._end]

	@property
	def text(self):
		return self.getText()

	def getTextWithFields(self):
		return [self.getText()]

	def _get_textLength(self):
		return max(self._end - self._start, 0)

	def _get_bookmark(self):
		return self.getText()

	# --- moving -------------------------------------------------------------------------------

	def move(self, unit, direction, endPoint=None):
		"""Moves this TextInfo by unit; returns how far it actually went."""
		new = self._start + direction if unit in (UNIT_CHARACTER,) else self._end + direction
		new = max(0, min(len(self._text), new))
		if new < self._start:
			self._end = self._start
			self._start = new
		else:
			self._start = self._end
			self._end = new
		return direction if 0 <= new <= len(self._text) else 0

	def expand(self, unit):
		"""Expands to cover the whole unit around the caret. Android text is one block, so
		every unit covers the whole text."""
		self._start, self._end = 0, len(self._text)

	def setFirstIfEmpty(self):
		if self._start == self._end:
			self._start, self._end = 0, len(self._text)
		return self

	def copy(self):
		out = type(self)(self.obj)
		out._start, out._end = self._start, self._end
		return out

	def updateCaret(self):
		pass

	def updateSelection(self):
		pass

	def compareEndPoints(self, other, which):
		a = self._end if "end" in which else self._start
		b = other._end if "end" in which else other._start
		return -1 if a < b else (1 if a > b else 0)

	def setEndPoint(self, other, which):
		if "end" in which:
			self._end = other._end
		else:
			self._start = other._start

	def collapse(self, end=False):
		if end:
			self._start = self._end
		else:
			self._end = self._start

	def isInField(self):
		return False

	def getFieldName(self):
		return None

	def getFormatField(self, formatConfig=None):
		return {}

	def __repr__(self):
		return "<TextInfo %r>" % self.getText()[:30]
