"""NVDA's browseMode compatibility module for navigation and web add-ons.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

import treeInterceptorHandler
import textInfos


def reportPassThrough(treeInterceptor, onlyIfChanged=True):
	pass


class QuickNavItem:
	def __init__(self, itemType, document):
		self.itemType = itemType
		self.document = document

	@property
	def label(self):
		return ""

	def moveTo(self):
		pass


class BrowseModeTreeInterceptor(treeInterceptorHandler.TreeInterceptor):
	passThrough = False

	def __init__(self, rootNVDAObject=None):
		super().__init__(rootNVDAObject)
		self.passThrough = False

	def _iterNodesByType(self, nodeType, direction="next", pos=None):
		return iter(())

	def _quickNavScript(self, gesture, itemType, direction, errorMessage, readUnit):
		pass

	@classmethod
	def addQuickNav(cls, itemType, key, nextDoc, nextError, prevDoc, prevError, readUnit=textInfos.UNIT_LINE):
		pass


class BrowseModeDocumentTreeInterceptor(BrowseModeTreeInterceptor):
	TextInfo = textInfos.TextInfo


class BrowseModeDocumentTextInfo(textInfos.TextInfo):
	pass


class DocumentWithTableNavigation(BrowseModeDocumentTreeInterceptor):
	pass
