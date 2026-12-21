# Nvidiator Android: wx.lib.newevent - creating custom event types, as dialogs sometimes do.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.


class _Evt:
	def __init__(self, name):
		self.name = name

	def __call__(self, *args, **kwargs):
		return self


def NewEvent():
	"""Returns (eventClass, binder): enough for dialogs that define their own events."""
	import wx

	name = "custom%d" % id(object())
	return _Evt(name), wx._binder(name)


def NewCommandEvent():
	return NewEvent()
