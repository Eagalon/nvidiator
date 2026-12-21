# Nvidiator Android: NVDA's textInfos.offsets, the offset-based TextInfo. An Offsets
# covers a span of an object's text by character positions; add-ons build bookmarks
# from them and hand them back later to restore a position.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.

from textInfos import TextInfo


class Offsets(TextInfo):
	"""A TextInfo addressed by character offsets into one object's text. The start and
	end offsets are the bookmark: two Offsets over the same object with the same span
	are the same position."""

	def __init__(self, startPos, endPos, obj=None):
		super().__init__(obj)
		self._start = max(0, min(len(self._text), int(startPos)))
		self._end = max(self._start, min(len(self._text), int(endPos)))

	@property
	def start(self):
		return self._start

	@start.setter
	def start(self, value):
		self._start = max(0, min(len(self._text), int(value)))

	@property
	def end(self):
		return self._end

	@end.setter
	def end(self, value):
		self._end = max(self._start, min(len(self._text), int(value)))

	def _get_bookmark(self):
		return Offsets(self._start, self._end, self.obj)

	def copy(self):
		out = Offsets(self._start, self._end, self.obj)
		return out

	def __eq__(self, other):
		return isinstance(other, Offsets) and (self._start, self._end) == (other._start, other._end) \
			and self.obj is other.obj

	def __hash__(self):
		return hash((self._start, self._end, id(self.obj)))

	def __repr__(self):
		return "Offsets(%d, %d)" % (self._start, self._end)


class OffsetsTextInfo(Offsets):
	"""NVDA's name for the offset-based TextInfo base class (add-ons subclass it or test
	isinstance against it)."""

	def __init__(self, obj=None, position=None, startPos=0, endPos=0):
		try:
			super().__init__(startPos, endPos, obj)
		except TypeError:
			TextInfo.__init__(self, obj)
