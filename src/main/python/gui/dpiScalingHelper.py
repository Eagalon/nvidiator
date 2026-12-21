# Nvidiator Android: gui.dpiScalingHelper, modelled on NVDA's own module (which add-ons
# subclass or mix in for DPI-aware sizes). Android scales its own views, so the scale
# factor is always 1 here; the helpers keep NVDA's API so dialog code runs unchanged.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.


def scaleSize(scaleFactor, size):
	"""Scale a size (a tuple or a single number) with the given factor, as NVDA does."""
	if isinstance(size, tuple):
		return (round(scaleFactor * size[0]), round(scaleFactor * size[1]))
	return round(scaleFactor * size)


def getScaleFactor(windowHandle: int) -> int:
	"""NVDA reads the Windows DPI for the window; Android has already laid the view out."""
	return 1


class DpiScalingHelperMixin:
	"""NVDA's mixin whose __init__ takes the window handle. Subclasses call wx init."""

	def __init__(self, windowHandle: int = 0):
		self._scaleFactor = getScaleFactor(windowHandle)

	def scaleSize(self, size):
		return scaleSize(getattr(self, "_scaleFactor", 1), size)


class DpiScalingHelperMixinWithoutInit:
	"""NVDA's mixin that reads the handle lazily, so no init call is needed."""

	_scaleFactor = None

	def scaleSize(self, size):
		if getattr(self, "_scaleFactor", None) is None:
			handle = getattr(self, "GetHandle", lambda: 0)()
			self._scaleFactor = getScaleFactor(handle)
		return scaleSize(self._scaleFactor, size)
