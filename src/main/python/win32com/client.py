# Nvidiator Android: win32com.client compatibility module.
# Covered by the GNU General Public License, version 2.
class _DispatchObj:
	def __init__(self, progId=""):
		self._progId = progId

	def __getattr__(self, name):
		if name.startswith("__"):
			raise AttributeError(name)
		return lambda *a, **kw: None


def Dispatch(progId, *args, **kwargs):
	return _DispatchObj(progId)


def DispatchEx(progId, *args, **kwargs):
	return _DispatchObj(progId)


def GetActiveObject(progId, *args, **kwargs):
	return _DispatchObj(progId)
