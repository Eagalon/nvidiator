"""NVDA's contentRecog.recogUi module.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

from NVDAObjects import NVDAObject
import ui


class RecogResultNVDAObject(NVDAObject):
	def __init__(self, parent=None, result=None):
		super().__init__(name=getattr(result, "text", "") or "")
		self.parent = parent
		self.result = result


def recognizeNavigatorObject(recognizer):
	ui.message("Recognizing...")
