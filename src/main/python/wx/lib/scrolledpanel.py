# Nvidiator Android: wx submodule. Part of Nvidiator Android; GNU General Public License, version 2.
import wx


class ScrolledPanel(wx.ScrolledWindow):
	def SetupScrolling(self, *args, **kwargs):
		pass

	def ScrollChildIntoView(self, child):
		pass

	def SetAutoLayout(self, v):
		pass

def __getattr__(name):
	if name.startswith("__") and name.endswith("__"):
		raise AttributeError(name)
	import wx
	return getattr(wx, name)
