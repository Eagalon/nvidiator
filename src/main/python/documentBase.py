"""NVDA's documentBase compatibility module.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

import baseObject
import textInfos


class TextContainerObject(baseObject.AutoPropertyObject):
	def makeTextInfo(self, position):
		return textInfos.TextInfo(self, position)


class DocumentWithTableNavigation(TextContainerObject):
	def _getTableCellCoords(self, info):
		return (0, 0, 0, 0)
