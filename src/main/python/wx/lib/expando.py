# Nvidiator Android: wx submodule. Part of Nvidiator Android; GNU General Public License, version 2.
import wx

ExpandoTextCtrl = wx.TextCtrl
EVT_ETC_LAYOUT_NEEDED = wx.EVT_TEXT

def __getattr__(name):
	if name.startswith("__") and name.endswith("__"):
		raise AttributeError(name)
	import wx
	return getattr(wx, name)
