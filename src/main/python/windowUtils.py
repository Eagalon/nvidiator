# Nvidiator Android: window utilities, for real through the reader service. On Windows
# these read window rects from Win32; here they read what Android actually knows: the
# focused node's screen bounds and the foreground window's package. Part of Nvidiator
# Android, an unofficial port of NVDA to Android. Covered by the GNU General
# Public License, version 2.

from locationHelper import Point, Rect


def getWindowRect(window):
	"""The screen rect of a window-ish object: the object's location when it is an NVDA
	object, otherwise the focused node's bounds. Returns None when Android knows nothing."""
	try:
		loc = getattr(window, "location", None)
		if loc is not None:
			return Rect(loc[0], loc[1], loc[0] + loc[2], loc[1] + loc[3])
	except Exception:
		pass
	try:
		from nvidiator import androidApi

		info = androidApi.focusBounds()
		if info:
			return Rect(info["left"], info["top"], info["left"] + info["width"],
				info["top"] + info["height"])
	except Exception:
		pass
	return None


def getForegroundWindow():
	"""The foreground window, as an object with .packageName (what Android calls a window)."""
	try:
		from nvidiator import androidApi

		pkg = androidApi.foregroundPackage()
		if pkg:
			import types

			return types.SimpleNamespace(packageName=pkg, windowHandle=None)
	except Exception:
		pass
	return None


def getCaretRect():
	"""The insertion point's rect from the reader's last known focus bounds."""
	r = getWindowRect(None)
	return r


class CustomWindow:
	"""NVDA's message-only window: a named sink that other code can find and send
	notifications to (remote's URL handler is one). Android has no window messages,
	so what exists here is the honest part of the contract: a window registers under
	its name for as long as it lives, is findable by that name, and destroy()
	releases it. Messages delivered through the real Windows mechanism do not exist
	on a phone, so a registered window simply receives none."""

	#: Every live window, by name; findByName answers from here.
	_windows = {}

	def __init__(self, windowName=None, windowClass=None):
		self.windowName = windowName
		self.windowClass = windowClass or windowName
		self._alive = True
		if windowName:
			type(self)._windows[windowName] = self

	@classmethod
	def findByName(cls, windowName):
		"""The live window registered under this name, or None."""
		return cls._windows.get(windowName)

	def destroy(self):
		"""Releases the window: it stops being findable and further destroys are
		harmless, exactly like destroying a real window twice."""
		if self._alive:
			self._alive = False
			if self.windowName in type(self)._windows:
				del type(self)._windows[self.windowName]
