# Nvidiator Android: brailleInput compatibility module for add-ons such as Emoticons.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.

import baseObject


class BrailleInputHandler(baseObject.AutoPropertyObject):
	"""Compatibility handler for NVDA's brailleInput.handler."""

	def __init__(self):
		self.table = None
		self.tether = "focus"
		self.currentFocus = None
		self._buffer = []

	def input(self, dots):
		return False

	def sendChars(self, chars):
		return False

	def flushCurrentWord(self):
		self._buffer.clear()

	def handleGainFocus(self, obj):
		self.currentFocus = obj

	def handleCaretMove(self, obj):
		pass


handler = BrailleInputHandler()


def initialize():
	global handler
	if handler is None:
		handler = BrailleInputHandler()


def terminate():
	pass
