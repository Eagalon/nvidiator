# Nvidiator Android: winKernel for add-ons, with real answers from Android.
# getPowerStatus / GetSystemPowerStatus / get_power_status read the phone's BatteryManager.
# GetTimeFormatEx / GetDateFormatEx format real dates and times for Clock and other add-ons.
# Not affiliated with NV Access. GPL v2.
import ctypes
import time

from nvidiator import winApi
from nvidiator.winApi import SYSTEM_POWER_STATUS, SYSTEMTIME, MEMORYSTATUSEX  # noqa: F401

PROCESS_QUERY_INFORMATION = 0x400
PROCESS_VM_READ = 0x10
SYNCHRONIZE = 0x100000
WAIT_OBJECT_0 = 0
WAIT_TIMEOUT = 0x102
INFINITE = 0xFFFFFFFF
SEE_MASK_NOCLOSEPROCESS = 0x40
LOCALE_USER_DEFAULT = 0x400
LOCALE_SYSTEM_DEFAULT = 0x800
LOCALE_NAME_USER_DEFAULT = None
LOCALE_NAME_SYSTEM_DEFAULT = "!x-sys-default-locale"
ACL_OFFLINE = 0
ACL_ONLINE = 1
ACL_UNKNOWN = 255
BATTERY_FLAG_HIGH = 1
BATTERY_FLAG_LOW = 2
BATTERY_FLAG_CRITICAL = 4
BATTERY_FLAG_CHARGING = 8
BATTERY_FLAG_NO_BATTERY = 128
BATTERY_FLAG_UNKNOWN = 255
TIME_NOSECONDS = 0x00000002
TIME_FORCE24HOURFORMAT = 0x00000008
DATE_SHORTDATE = 0x00000001
DATE_LONGDATE = 0x00000002
# Windows file constants that add-ons combine with | (they were functions before 2.7)
FILE_SHARE_READ = 1
FILE_SHARE_WRITE = 2
FILE_SHARE_DELETE = 4
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
CREATE_NEW = 1
CREATE_ALWAYS = 2
OPEN_EXISTING = 3
OPEN_ALWAYS = 4
FILE_ATTRIBUTE_NORMAL = 0x80
FILE_FLAG_OVERLAPPED = 0x40000000
FILE_FLAG_BACKUP_SEMANTICS = 0x2000000
FILE_LIST_DIRECTORY = 1
INVALID_HANDLE_VALUE = -1
STILL_ACTIVE = 259


def GetSystemPowerStatus(status=None):
	"""Fills the struct (or a new one) and answers it like NVDA's winKernel."""
	if status is None:
		status = SYSTEM_POWER_STATUS()
	winApi.fillPowerStatus(status)
	return status


def getPowerStatus():
	"""A SYSTEM_POWER_STATUS with the phone's real battery state."""
	return GetSystemPowerStatus()


get_power_status = getPowerStatus
getSystemPowerStatus = getPowerStatus


def isCharging() -> bool:
	return bool(getPowerStatus().BatteryFlag & BATTERY_FLAG_CHARGING)


def GetTimeFormatEx(localeName, flags, date, format):
	"""NVDA's winKernel.GetTimeFormatEx: formats a time using Python's datetime."""
	return winApi.formatTime(localeName, flags, date, format)


def GetDateFormatEx(localeName, flags, date, format):
	"""NVDA's winKernel.GetDateFormatEx: formats a date using Python's datetime."""
	return winApi.formatDate(localeName, flags, date, format)


def GetTimeFormat(locale, flags, date, format):
	return winApi.formatTime(locale, flags, date, format)


def GetDateFormat(locale, flags, date, format):
	return winApi.formatDate(locale, flags, date, format)


def GetLocalTime():
	st = SYSTEMTIME()
	winApi.kernel32Function("GetLocalTime")(st)
	return st


def GetSystemTime():
	st = SYSTEMTIME()
	winApi.kernel32Function("GetSystemTime")(st)
	return st


def GlobalMemoryStatusEx():
	ms = MEMORYSTATUSEX()
	ms.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
	winApi.kernel32Function("GlobalMemoryStatusEx")(ms)
	return ms


def GetTickCount():
	return winApi.tickCount()


def GetTickCount64():
	return winApi.tickCount64()


def Beep(frequency, duration):
	winApi.beep(frequency, duration)
	return True


def GetLastError():
	return 0


def SetLastError(code=0):
	return None


def GetCurrentProcessId():
	return winApi.kernel32Function("GetCurrentProcessId")()


def GetCurrentThreadId():
	return winApi.kernel32Function("GetCurrentThreadId")()


def GetThreadLocale():
	return 0x0409


def GetUserDefaultUILanguage():
	return 0x0409


def GetUserDefaultLCID():
	return 0x0409


def GetLocaleInfo(*args, **kwargs):
	return winApi._localeName()


def closeHandle(handle):
	return True


CloseHandle = closeHandle


def openProcess(*args, **kwargs):
	return 1


def waitForSingleObject(handle, timeout):
	if timeout not in (None, INFINITE) and timeout > 0:
		time.sleep(min(timeout, 1000) / 1000.0)
	return WAIT_OBJECT_0


def GetModuleHandle(name=None):
	return 1


def __getattr__(name):
	# Anything else an add-on asks of winKernel is a harmless no-op that answers 0, and the
	# add-on health check notes it.
	if name.startswith("__"):
		raise AttributeError(name)
	try:
		from nvidiator.compat import _note

		_note("winKernel." + name)
	except Exception:
		pass

	def _nothing(*args, **kwargs):
		return 0

	return _nothing
