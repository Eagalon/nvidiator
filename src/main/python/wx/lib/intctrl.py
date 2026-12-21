# Nvidiator Android: wx submodule. Part of Nvidiator Android; GNU General Public License, version 2.
import wx


class IntCtrl(wx.SpinCtrl):
	def __init__(self, parent, id=-1, value=0, pos=None, size=None, style=0, validator=None, min=None, max=None, limited=False, allow_none=False, allow_long=False, name="", **kw):
		super().__init__(parent, id, value=str(value), min=min if min is not None else -2**31, max=max if max is not None else 2**31 - 1, initial=value, name=name)

	def SetBounds(self, lo=None, hi=None):
		pass

	def SetLimited(self, v):
		pass

	def SetNoneAllowed(self, v):
		pass


EVT_INT = wx.EVT_TEXT

def __getattr__(name):
	if name.startswith("__") and name.endswith("__"):
		raise AttributeError(name)
	import wx
	return getattr(wx, name)
