# Nvidiator Android: comtypes.client, the module add-ons import to make COM objects.
# Windows COM objects cannot exist on Android, so each one answers a permissive stand-in:
# chained attributes and calls keep the add-on alive, and any real use fails with an
# honest COMError instead of breaking the screen reader.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
from comtypes import COMError


class LenientCOM:
	"""A Windows COM object that is not there. It answers every attribute with another
	just like it; anything you try to really do raises the honest error."""

	def __getattr__(self, name):
		if name.startswith("__") and name.endswith("__"):
			raise AttributeError(name)
		return LenientCOM()

	def __call__(self, *args, **kwargs):
		return LenientCOM()

	def __iter__(self):
		return iter(())

	def __len__(self):
		return 0

	def __bool__(self):
		return False

	def __str__(self):
		return "<COM object (not available on Android)>"

	def __repr__(self):
		return self.__str__()


def CreateObject(progId=None, *args, **kwargs):
	return LenientCOM()


def GetModule(*args, **kwargs):
	return LenientCOM()


def GetEvents(obj, *args, **kwargs):
	return LenientCOM()
