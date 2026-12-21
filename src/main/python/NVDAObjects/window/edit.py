# Nvidiator Android: NVDAObjects.window.edit compatibility.
# Covered by the GNU General Public License, version 2.
from NVDAObjects.behaviors import EditableText, EditableTextWithoutAutoSelectDetection


class Edit(EditableTextWithoutAutoSelectDetection):
	pass


class RichEdit(Edit):
	pass


class RichEdit20(RichEdit):
	pass


class RichEdit50(RichEdit20):
	pass


class ITextDocumentTextInfo(EditableText):
	pass
