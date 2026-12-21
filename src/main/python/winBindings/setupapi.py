# Nvidiator Android: setupapi.dll's data structures and enumerations, exactly as NVDA
# binds them, plus the function entry points. The structures are real ctypes, so
# add-ons can declare argtypes with them; the functions answer 0, and add-on code
# reads that as "no device information set", which is the truth on a phone.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.

from ctypes import POINTER, Structure, c_void_p, c_wchar_p
from ctypes.wintypes import BOOL, DWORD, HWND, PDWORD, PULONG, ULONG, WCHAR
from enum import IntEnum

from comtypes import GUID


class DIGCF(IntEnum):
	"""Flags for the Flags parameter of SetupDiGetClassDevs."""

	PRESENT = 0x02
	DEVICEINTERFACE = 0x10


class SPDRP(IntEnum):
	"""Values for the Property parameter of SetupDiGetDeviceRegistryProperty."""

	DEVICEDESC = 0x00
	HARDWAREID = 0x01
	FRIENDLYNAME = 0x0C
	LOCATION_INFORMATION = 0x0D


HDEVINFO = c_void_p


class DEVPROPKEY(Structure):
	"""A device property key in the unified device property model."""

	_fields_ = (
		("DEVPROPGUID", GUID),
		("DEVPROPID", ULONG),
	)


class SP_DEVINFO_DATA(Structure):
	"""Defines one device instance in a device information set."""

	_fields_ = (
		("cbSize", DWORD),
		("ClassGuid", GUID),
		("DevInst", DWORD),
		("Reserved", PULONG),
	)

	def __str__(self):
		return "ClassGuid:%s DevInst:%s" % (self.ClassGuid, self.DevInst)


class SP_DEVICE_INTERFACE_DATA(Structure):
	"""Defines one device interface in a device information set."""

	_fields_ = (
		("cbSize", DWORD),
		("InterfaceClassGuid", GUID),
		("Flags", DWORD),
		("Reserved", PULONG),
	)

	def __str__(self):
		return "InterfaceClassGuid:%s Flags:%s" % (self.InterfaceClassGuid, self.Flags)


PSP_DEVINFO_DATA = POINTER(SP_DEVINFO_DATA)
PSP_DEVICE_INTERFACE_DATA = POINTER(SP_DEVICE_INTERFACE_DATA)
PSP_DEVICE_INTERFACE_DETAIL_DATA = c_void_p

GUID_CLASS_COMPORT = GUID("{86e0d1e0-8089-11d0-9ce4-08003e301f73}")
GUID_DEVINTERFACE_USB_DEVICE = GUID("{a5dcbf10-6530-11d2-901f-00c04fb951ed}")
DEVPKEY_Device_BusReportedDeviceDesc = DEVPROPKEY(GUID("{540b947e-8b40-45bc-a8a2-6a0b894cbda2}"), 4)


def _notOnAndroid(*args, **kwargs):
	"""The setupapi entry point: Windows would answer a device set or a property; here
	there is no device tree, so the call answers 0."""
	return 0


SetupDiDestroyDeviceInfoList = _notOnAndroid
SetupDiGetClassDevs = _notOnAndroid
SetupDiGetDeviceProperty = _notOnAndroid
SetupDiEnumDeviceInterfaces = _notOnAndroid
SetupDiGetDeviceInterfaceDetail = _notOnAndroid
SetupDiGetDeviceRegistryProperty = _notOnAndroid
SetupDiEnumDeviceInfo = _notOnAndroid
