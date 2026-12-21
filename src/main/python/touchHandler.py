"""NVDA's touchHandler module.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

availableTouchModes = ["text", "object"]
touchModeLabels = {"text": "text mode", "object": "object mode"}


class TouchHandler:
	def __init__(self):
		self._curTouchMode = "object"

	@property
	def curTouchMode(self):
		return self._curTouchMode

	@curTouchMode.setter
	def curTouchMode(self, mode):
		if mode in availableTouchModes:
			self._curTouchMode = mode


handler = TouchHandler()


def touchSupported():
	return True
