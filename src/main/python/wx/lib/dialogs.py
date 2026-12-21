# Nvidiator Android: wx submodule. Part of Nvidiator Android; GNU General Public License, version 2.
import wx


class ScrolledMessageDialog:
	def __init__(self, parent=None, msg="", caption="", *a, **k):
		self._m, self._c = msg, caption

	def ShowModal(self):
		return wx.MessageBox(self._m, self._c)

	def Show(self, show=True):
		return self.ShowModal()

	def Destroy(self):
		pass

def __getattr__(name):
	if name.startswith("__") and name.endswith("__"):
		raise AttributeError(name)
	import wx
	return getattr(wx, name)
