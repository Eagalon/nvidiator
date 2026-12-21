# Nvidiator Android: a stand-in for comtypes, the Windows COM library add-ons import at
# load time (OCR add-ons and friends). Importing works so the add-on loads; actually
# creating a COM object cannot work on Android, and says so clearly when it is tried.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.


class COMError(Exception):
	"""Raised where Windows would refuse a COM call."""

	def __init__(self, what="Not available on Android"):
		super().__init__(what)


class HRESULT(int):
	pass


import ctypes as _ct


class GUID(_ct.Structure):
	"""A real ctypes GUID: resourceMonitor's wlanapi puts it straight into
	Structure._fields_, where only C types are allowed. Constructing from the
	Windows string form still works, and str() answers the same form back."""

	_fields_ = [
		("Data1", _ct.c_ulong),
		("Data2", _ct.c_ushort),
		("Data3", _ct.c_ushort),
		("Data4", _ct.c_ubyte * 8),
	]

	def __init__(self, s=""):
		super().__init__()
		text = str(s).strip("{}() \t")
		if text:
			parts = text.split("-")
			try:
				if len(parts) == 5:
					self.Data1 = int(parts[0], 16)
					self.Data2 = int(parts[1], 16)
					self.Data3 = int(parts[2], 16)
					tail = parts[3] + parts[4]
					for i in range(8):
						self.Data4[i] = int(tail[i * 2:i * 2 + 2], 16)
			except ValueError:
				pass

	def __str__(self):
		d4 = "".join("%02x" % b for b in self.Data4[:2])
		d6 = "".join("%02x" % b for b in self.Data4[2:])
		return "%08x-%04x-%04x-%s-%s" % (self.Data1, self.Data2, self.Data3, d4, d6)

	def __eq__(self, other):
		return str(self).lower() == str(other).lower()

	def __hash__(self):
		return hash(str(self).lower())


def CoCreateInstance(cls, *args, **kwargs):
	raise COMError("Windows COM objects do not exist on Android")


def CoInitialize(*args, **kwargs):
	return 0


def CoUninitialize(*args, **kwargs):
	return 0


#: COM class-context flags: the constants add-ons pass to CoCreateInstance. On a phone
#: no server exists, so every value is the same honest zero.
CLSCTX_ALL = 0
CLSCTX_INPROC_SERVER = 1
CLSCTX_LOCAL_SERVER = 4
CLSCTX_REMOTE_SERVER = 16
CLSCTX_SERVER = CLSCTX_INPROC_SERVER | CLSCTX_LOCAL_SERVER


class IUnknown(_ct.Structure):
	"""The base class every COM interface subclasses. On Android the interfaces define
	cleanly (their _iid_ and _methods_ are kept as written) and instances carry no
	Windows object behind them; calls through them say so. The class is a real ctypes
	Structure - an empty one - so add-ons' POINTER(...) declarations keep working."""

	_fields_ = []

	def __init__(self, *args, **kwargs):
		super().__init__()


def COMMETHOD(imodelist, *args):
	"""One COM method declaration. Windows turns it into a callable that marshals the
	arguments; on Android the declaration is kept and calling the method answers the
	Windows "call failed" HRESULT (E_NOTIMPL), so add-on logic that checks failures
	takes its normal path."""

	def _comMethod(*args, **kwargs):
		return HRESULT(-2147467263)  # E_NOTIMPL

	_comMethod.__name__ = (imodelist[2] if len(imodelist) > 2 and isinstance(imodelist[2], str) else "commethod")
	return _comMethod


def CoGetClassObject(*args, **kwargs):
	raise COMError("Windows COM objects do not exist on Android")


def CoTaskMemAlloc(size=0):
	return 0


def CoTaskMemFree(ptr=0):
	return 0
