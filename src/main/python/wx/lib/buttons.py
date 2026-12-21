# Nvidiator Android: wx submodule. Part of Nvidiator Android; GNU General Public License, version 2.
import wx

GenButton = GenBitmapButton = GenToggleButton = GenBitmapToggleButton = GenBitmapTextButton = wx.Button

def __getattr__(name):
	if name.startswith("__") and name.endswith("__"):
		raise AttributeError(name)
	import wx
	return getattr(wx, name)
