# Nvidiator Android: comtypes.client. Creating a real COM object cannot work on a
# phone; this answers with an object whose every attribute reads as empty - zero
# counts, empty lists, no-op calls - which is the truth: a scanner-less
# DeviceManager, a session-less audio store. Add-ons that scan for devices at
# import time (tesseract OCR's WIA list) then load and say "no scanner found".
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.

from logHandler import log  # noqa: F401  (matches what real comtypes.client imports use)


class _EmptyComProperty:
	"""One attribute of an empty COM object: a zero count, an empty sequence, a call
	that answers another empty object."""

	count = 0

	def __getitem__(self, i):
		raise IndexError("no items")

	def __call__(self, *args, **kwargs):
		return _EmptyComProperty()

	def __iter__(self):
		return iter(())

	def __len__(self):
		return 0

	def __bool__(self):
		return False


class _EmptyComObject(_EmptyComProperty):
	def __getattr__(self, name):
		_prop = _EmptyComProperty()
		setattr(self, name, _prop)
		return _prop


def CreateObject(progid, *args, **kwargs):
	"""The one call add-ons use to reach Windows COM. Windows would build the object;
	here the answer is the empty one described above."""
	log.info("comtypes.client.CreateObject(%r): Windows COM does not exist on Android, answering an empty object" % (progid,))
	return _EmptyComObject()


def GetModule(*args, **kwargs):
	return _EmptyComObject()


def PumpEvents(*args, **kwargs):
	return 0
