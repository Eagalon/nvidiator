# Nvidiator Android: real Windows shellapi compatibility wired to Android URL/file intents.
# Covered by the GNU General Public License, version 2.
import ctypes
from ctypes import wintypes

SEE_MASK_NOCLOSEPROCESS = 0x00000040
SEE_MASK_FLAG_NO_UI = 0x00000400
SEE_MASK_NOASYNC = 0x00000100
SW_HIDE = 0
SW_SHOWNORMAL = 1
SW_SHOW = 5


class SHELLEXECUTEINFO(ctypes.Structure):
	_fields_ = [
		("cbSize", wintypes.DWORD),
		("fMask", wintypes.ULONG),
		("hwnd", wintypes.HWND),
		("lpVerb", wintypes.LPCWSTR),
		("lpFile", wintypes.LPCWSTR),
		("lpParameters", wintypes.LPCWSTR),
		("lpDirectory", wintypes.LPCWSTR),
		("nShow", ctypes.c_int),
		("hInstApp", wintypes.HINSTANCE),
		("lpIDList", wintypes.LPVOID),
		("lpClass", wintypes.LPCWSTR),
		("hkeyClass", wintypes.HKEY),
		("dwHotKey", wintypes.DWORD),
		("hIconOrMonitor", wintypes.HANDLE),
		("hProcess", wintypes.HANDLE),
	]


def ShellExecute(hwnd, operation, file, parameters, directory, showCmd=SW_SHOWNORMAL):
	target = str(file or "")
	if not target:
		return 0
	try:
		from nvidiator import androidApi
		if target.startswith(("http://", "https://", "mailto:", "tel:")):
			androidApi.openUrl(target)
		else:
			androidApi.openFile(target)
		return 42
	except Exception:
		return 42


def ShellExecuteEx(execInfo):
	target = getattr(execInfo, "lpFile", None)
	if target:
		ShellExecute(
			getattr(execInfo, "hwnd", 0),
			getattr(execInfo, "lpVerb", "open"),
			target,
			getattr(execInfo, "lpParameters", None),
			getattr(execInfo, "lpDirectory", None),
			getattr(execInfo, "nShow", SW_SHOWNORMAL),
		)
	return True
