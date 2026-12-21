# Nvidiator Android: bthprops.cpl's Bluetooth structures and entry points. The
# structures are the real ctypes definitions; the functions answer 0 - a phone has no
# Bluetooth radios Windows would enumerate, so every search finds none.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.

from ctypes import POINTER, Structure, c_void_p
from ctypes.wintypes import BOOL, DWORD, HANDLE, ULONG, WCHAR, WORD

from comtypes import GUID


class BLUETOOTH_ADDRESS(Structure):
	_fields_ = (("ulLong", ULONG),)


class SYSTEMTIME(Structure):
	_fields_ = (
		("wYear", WORD),
		("wMonth", WORD),
		("wDayOfWeek", WORD),
		("wDay", WORD),
		("wHour", WORD),
		("wMinute", WORD),
		("wSecond", WORD),
		("wMilliseconds", WORD),
	)


class BLUETOOTH_DEVICE_INFO(Structure):
	"""One Bluetooth device as the search functions fill it in."""

	_fields_ = (
		("dwSize", DWORD),
		("Address", BLUETOOTH_ADDRESS),
		("ulClassofDevice", ULONG),
		("fConnected", BOOL),
		("fRemembered", BOOL),
		("fAuthenticated", BOOL),
		("stLastSeen", SYSTEMTIME),
		("stLastUsed", SYSTEMTIME),
		("szName", WCHAR * 248),
	)


class BLUETOOTH_FIND_RADIO_PARAMS(Structure):
	_fields_ = (("dwSize", DWORD),)


def _notOnAndroid(*args, **kwargs):
	"""The bthprops entry point: no radios exist here, so every search answers 0."""
	return 0


BluetoothFindFirstRadio = _notOnAndroid
BluetoothFindNextRadio = _notOnAndroid
BluetoothFindRadioClose = _notOnAndroid
BluetoothFindFirstDevice = _notOnAndroid
BluetoothFindNextDevice = _notOnAndroid
BluetoothFindDeviceClose = _notOnAndroid
BluetoothGetDeviceInfo = _notOnAndroid
