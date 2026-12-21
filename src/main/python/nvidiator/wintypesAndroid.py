# Nvidiator Android: real ctypes.wintypes using genuine ctypes C types so add-ons that
# declare ctypes.Structure._fields_ or argtypes with wintypes.DWORD, HWND, RECT, POINT, etc.
# work cleanly on Android instead of crashing with "must be a ctypes type".
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.

import ctypes

BYTE = ctypes.c_ubyte
WORD = ctypes.c_ushort
DWORD = ctypes.c_uint32
CHAR = ctypes.c_char
WCHAR = ctypes.c_wchar
UINT = ctypes.c_uint
INT = ctypes.c_int
DOUBLE = ctypes.c_double
FLOAT = ctypes.c_float
BOOLEAN = BYTE
BOOL = ctypes.c_int
SHORT = ctypes.c_short
USHORT = ctypes.c_ushort
LONG = ctypes.c_int32
ULONG = ctypes.c_uint32
LARGE_INTEGER = ctypes.c_int64
ULARGE_INTEGER = ctypes.c_uint64
VARIANT_BOOL = ctypes.c_short
HRESULT = ctypes.c_int32

LPCOLESTR = LPOLESTR = OLESTR = ctypes.c_wchar_p
LPCWSTR = LPWSTR = ctypes.c_wchar_p
LPCSTR = LPSTR = ctypes.c_char_p
LPCVOID = LPVOID = ctypes.c_void_p

WPARAM = ctypes.c_size_t
LPARAM = ctypes.c_ssize_t
LRESULT = ctypes.c_ssize_t

ATOM = WORD
LANGID = WORD
COLORREF = DWORD
LGRPID = DWORD
LCTYPE = DWORD
LCID = DWORD

HANDLE = ctypes.c_void_p
HACCEL = HANDLE
HBITMAP = HANDLE
HBRUSH = HANDLE
HCOLORSPACE = HANDLE
HDC = HANDLE
HDESK = HANDLE
HDWP = HANDLE
HENHMETAFILE = HANDLE
HFONT = HANDLE
HGDIOBJ = HANDLE
HGLOBAL = HANDLE
HHOOK = HANDLE
HICON = HANDLE
HINSTANCE = HANDLE
HKEY = HANDLE
HKL = HANDLE
HLOCAL = HANDLE
HMENU = HANDLE
HMETAFILE = HANDLE
HMODULE = HANDLE
HMONITOR = HANDLE
HPALETTE = HANDLE
HPEN = HANDLE
HRGN = HANDLE
HRSRC = HANDLE
HSTR = HANDLE
HTASK = HANDLE
HWINSTA = HANDLE
HWND = HANDLE
SC_HANDLE = HANDLE
SERVICE_STATUS_HANDLE = HANDLE


class RECT(ctypes.Structure):
	_fields_ = [
		("left", LONG),
		("top", LONG),
		("right", LONG),
		("bottom", LONG),
	]


tagRECT = _RECTL = RECTL = RECT


class _SMALL_RECT(ctypes.Structure):
	_fields_ = [
		("Left", SHORT),
		("Top", SHORT),
		("Right", SHORT),
		("Bottom", SHORT),
	]


SMALL_RECT = _SMALL_RECT


class _COORD(ctypes.Structure):
	_fields_ = [
		("X", SHORT),
		("Y", SHORT),
	]


COORD = _COORD


class POINT(ctypes.Structure):
	_fields_ = [
		("x", LONG),
		("y", LONG),
	]


tagPOINT = _POINTL = POINTL = POINT


class SIZE(ctypes.Structure):
	_fields_ = [
		("cx", LONG),
		("cy", LONG),
	]


tagSIZE = SIZEL = SIZE


class FILETIME(ctypes.Structure):
	_fields_ = [
		("dwLowDateTime", DWORD),
		("dwHighDateTime", DWORD),
	]


_FILETIME = FILETIME


class MSG(ctypes.Structure):
	_fields_ = [
		("hWnd", HWND),
		("message", UINT),
		("wParam", WPARAM),
		("lParam", LPARAM),
		("time", DWORD),
		("pt", POINT),
	]


tagMSG = MSG
MAX_PATH = 260


class WIN32_FIND_DATAA(ctypes.Structure):
	_fields_ = [
		("dwFileAttributes", DWORD),
		("ftCreationTime", FILETIME),
		("ftLastAccessTime", FILETIME),
		("ftLastWriteTime", FILETIME),
		("nFileSizeHigh", DWORD),
		("nFileSizeLow", DWORD),
		("dwReserved0", DWORD),
		("dwReserved1", DWORD),
		("cFileName", CHAR * MAX_PATH),
		("cAlternateFileName", CHAR * 14),
	]


class WIN32_FIND_DATAW(ctypes.Structure):
	_fields_ = [
		("dwFileAttributes", DWORD),
		("ftCreationTime", FILETIME),
		("ftLastAccessTime", FILETIME),
		("ftLastWriteTime", FILETIME),
		("nFileSizeHigh", DWORD),
		("nFileSizeLow", DWORD),
		("dwReserved0", DWORD),
		("dwReserved1", DWORD),
		("cFileName", WCHAR * MAX_PATH),
		("cAlternateFileName", WCHAR * 14),
	]


PBOOL = LPBOOL = ctypes.POINTER(BOOL)
PBOOLEAN = ctypes.POINTER(BOOLEAN)
PBYTE = LPBYTE = ctypes.POINTER(BYTE)
PCHAR = ctypes.POINTER(CHAR)
PCOLORREF = ctypes.POINTER(COLORREF)
PDWORD = LPDWORD = ctypes.POINTER(DWORD)
PFILETIME = LPFILETIME = ctypes.POINTER(FILETIME)
PFLOAT = ctypes.POINTER(FLOAT)
PDOUBLE = ctypes.POINTER(DOUBLE)
PHANDLE = LPHANDLE = ctypes.POINTER(HANDLE)
PHKEY = ctypes.POINTER(HKEY)
PINT = LPINT = ctypes.POINTER(INT)
PLARGE_INTEGER = ctypes.POINTER(LARGE_INTEGER)
PLCID = ctypes.POINTER(LCID)
PLONG = LPLONG = ctypes.POINTER(LONG)
PMSG = LPMSG = ctypes.POINTER(MSG)
PPOINT = LPPOINT = ctypes.POINTER(POINT)
PPOINTL = ctypes.POINTER(POINTL)
PRECT = LPRECT = ctypes.POINTER(RECT)
PRECTL = LPRECTL = ctypes.POINTER(RECTL)
PSHORT = ctypes.POINTER(SHORT)
PSIZE = LPSIZE = ctypes.POINTER(SIZE)
PSIZEL = LPSIZEL = ctypes.POINTER(SIZEL)
PSMALL_RECT = ctypes.POINTER(SMALL_RECT)
PUINT = LPUINT = ctypes.POINTER(UINT)
PULARGE_INTEGER = ctypes.POINTER(ULARGE_INTEGER)
PULONG = ctypes.POINTER(ULONG)
PUSHORT = ctypes.POINTER(USHORT)
PWCHAR = ctypes.POINTER(WCHAR)
PWORD = LPWORD = ctypes.POINTER(WORD)
PWIN32_FIND_DATAA = LPWIN32_FIND_DATAA = ctypes.POINTER(WIN32_FIND_DATAA)
PWIN32_FIND_DATAW = LPWIN32_FIND_DATAW = ctypes.POINTER(WIN32_FIND_DATAW)


def RGB(red, green, blue):
	return (int(red) & 0xFF) | ((int(green) & 0xFF) << 8) | ((int(blue) & 0xFF) << 16)


def __getattr__(name):
	if name.startswith("__") and name.endswith("__"):
		raise AttributeError(name)
	# Unknown handle/pointer types return c_void_p so ctypes.Structure._fields_ never crashes.
	if name.startswith(("H", "LP", "P")):
		return ctypes.c_void_p
	return ctypes.c_uint32
