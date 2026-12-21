# Nvidiator Android: wx submodule. Part of Nvidiator Android; GNU General Public License, version 2.
import wx

import re


class HtmlWindow(wx.TextCtrl):
	"""Shows a page as readable text: tags are removed, links keep their words."""

	def __init__(self, parent, id=-1, pos=None, size=None, style=0, name=""):
		super().__init__(parent, id, "", pos, size, style | wx.TE_MULTILINE | wx.TE_READONLY, name)

	def SetPage(self, source):
		text = re.sub(r"(?is)<(script|style).*?</\\1>", " ", str(source))
		text = re.sub(r"(?i)<br\\s*/?>|</p>|</li>|</h\\d>|</tr>", "\\n", text)
		text = re.sub(r"<[^>]+>", "", text)
		import html as _h

		self.SetValue(_h.unescape(text).strip())
		return True

	SetPageText = SetPage

	def ToText(self):
		return self.GetValue()

	def AppendToPage(self, src):
		self.SetPage(self.GetValue() + str(src))

	def LoadPage(self, loc):
		return False

	def SetBorders(self, n):
		pass

	def SetStandardFonts(self, *a, **k):
		pass

	def SetFonts(self, *a, **k):
		pass


HW_DEFAULT_STYLE = 0
HW_SCROLLBAR_AUTO = 0
HW_NO_SELECTION = 0

def __getattr__(name):
	if name.startswith("__") and name.endswith("__"):
		raise AttributeError(name)
	import wx
	return getattr(wx, name)
