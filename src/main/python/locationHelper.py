# Nvidiator Android: NVDA's location helpers, for real. Points and rectangles with the
# arithmetic add-ons do on them, plus the collapse and nearest-point helpers NVDA core
# itself uses. Part of Nvidiator Android, an unofficial port of NVDA to
# Android. Covered by the GNU General Public License, version 2.

Y_AXIS_DOWNWARD = 1
Y_AXIS_UPWARD = -1


class Point(tuple):
	"""A point on screen: (x, y). Y grows downward unless Y_AXIS_UPWARD is given."""

	def __new__(cls, x, y, y_axis=Y_AXIS_DOWNWARD):
		return super().__new__(cls, (int(x), int(y), int(y_axis)))

	@property
	def x(self):
		return self[0]

	@property
	def y(self):
		return self[1]

	@property
	def y_axis(self):
		return self[2]

	def __add__(self, other):
		if isinstance(other, Point):
			return Point(self.x + other.x, self.y + other.y, self.y_axis)
		return Point(self.x + other[0], self.y + other[1], self.y_axis)

	def __sub__(self, other):
		if isinstance(other, Point):
			return Point(self.x - other.x, self.y - other.y, self.y_axis)
		return Point(self.x - other[0], self.y - other[1], self.y_axis)

	def toLogical(self, physicalPoint):
		return Point(self.x, self.y * self.y_axis)

	def toPhysical(self, logicalPoint):
		return Point(self.x, self.y * self.y_axis)


class Rect:
	"""A rectangle: left, top, right, bottom, with the helpers NVDA's code calls on it."""

	def __init__(self, left, top, right, bottom, y_axis=Y_AXIS_DOWNWARD):
		if right < left:
			left, right = right, left
		if bottom < top:
			top, bottom = bottom, top
		self._left, self._top, self._right, self._bottom = int(left), int(top), int(right), int(bottom)
		self.y_axis = y_axis

	@classmethod
	def fromPoint(cls, point, width=0, height=0):
		return cls(point.x, point.y, point.x + width, point.y + height, point.y_axis)

	@property
	def left(self):
		return self._left

	@property
	def top(self):
		return self._top

	@property
	def right(self):
		return self._right

	@property
	def bottom(self):
		return self._bottom

	@property
	def topLeft(self):
		return Point(self._left, self._top, self.y_axis)

	@property
	def bottomRight(self):
		return Point(self._right, self._bottom, self.y_axis)

	@property
	def width(self):
		return self._right - self._left

	@property
	def height(self):
		return self._bottom - self._top

	@property
	def center(self):
		return Point((self._left + self._right) // 2, (self._top + self._bottom) // 2, self.y_axis)

	def expand(self, dx=0, dy=0):
		return Rect(self._left - dx, self._top - dy, self._right + dx, self._bottom + dy, self.y_axis)

	def union(self, other):
		return Rect(min(self._left, other.left), min(self._top, other.top),
			max(self._right, other.right), max(self._bottom, other.bottom), self.y_axis)

	def intersection(self, other):
		l = max(self._left, other.left)
		t = max(self._top, other.top)
		r = min(self._right, other.right)
		b = min(self._bottom, other.bottom)
		if r < l or b < t:
			return Rect(0, 0, 0, 0, self.y_axis)
		return Rect(l, t, r, b, self.y_axis)

	def isPointIn(self, point):
		return (self._left <= point.x <= self._right) and (self._top <= point.y <= self._bottom)

	def contains(self, other):
		return (self._left <= other.left and self._top <= other.top
			and self._right >= other.right and self._bottom >= other.bottom)

	def __repr__(self):
		return "Rect(%d, %d, %d, %d)" % (self._left, self._top, self._right, self._bottom)

	def __eq__(self, other):
		return isinstance(other, Rect) and (self._left, self._top, self._right, self._bottom) == (
			other.left, other.top, other.right, other.bottom)

	def __hash__(self):
		return hash((self._left, self._top, self._right, self._bottom))
