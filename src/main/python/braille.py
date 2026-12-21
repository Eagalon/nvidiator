"""NVDA's braille module for add-ons that send braille messages or inspect display state.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

from extensionPoints import Action, Filter

pre_writeCells = Action()
filter_displaySize = Filter()
displayChanged = Action()


class Region:
	def __init__(self):
		self.rawText = ""
		self.brailleCells = []
		self.cursorPos = None

	def update(self):
		pass


class TextRegion(Region):
	def __init__(self, text=""):
		super().__init__()
		self.rawText = str(text or "")


class NVDAObjectRegion(Region):
	def __init__(self, obj, appendText=""):
		super().__init__()
		self.obj = obj
		self.rawText = str(getattr(obj, "name", "") or "") + str(appendText or "")


class BrailleBuffer:
	def __init__(self, handler=None):
		self.handler = handler
		self.regions = []
		self.windowStartPos = 0
		self.windowEndPos = 0

	def clear(self):
		self.regions.clear()

	def update(self):
		pass


class BrailleDisplayDriver:
	name = "noBraille"
	description = "No braille"
	numCells = 0

	def display(self, cells):
		pass

	def terminate(self):
		pass


class BrailleHandler:
	def __init__(self):
		self.enabled = False
		self.display = BrailleDisplayDriver()
		self.displaySize = 0
		self.mainBuffer = BrailleBuffer(self)
		self.messageBuffer = BrailleBuffer(self)
		self.buffer = self.mainBuffer
		self._lastMessage = ""

	def message(self, text):
		self._lastMessage = str(text or "")

	def handleGainFocus(self, obj):
		pass

	def handleUpdate(self, obj):
		pass

	def update(self):
		pass

	def setDisplayByName(self, name, isFallback=False):
		return name == "noBraille"


handler = BrailleHandler()


def getDisplayList():
	return [("noBraille", "No braille")]
