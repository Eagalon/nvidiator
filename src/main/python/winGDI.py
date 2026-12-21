"""NVDA's winGDI module with Win32 GDI structures and helpers.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

import ctypes
from ctypes import wintypes

BI_RGB = 0
DIB_RGB_COLORS = 0
SRCCOPY = 0x00CC0020
LF_FACESIZE = 32


class RGBQUAD(ctypes.Structure):
	_fields_ = [("rgbBlue", ctypes.c_ubyte), ("rgbGreen", ctypes.c_ubyte), ("rgbRed", ctypes.c_ubyte), ("rgbReserved", ctypes.c_ubyte)]


class BITMAPINFOHEADER(ctypes.Structure):
	_fields_ = [
		("biSize", wintypes.DWORD),
		("biWidth", wintypes.LONG),
		("biHeight", wintypes.LONG),
		("biPlanes", wintypes.WORD),
		("biBitCount", wintypes.WORD),
		("biCompression", wintypes.DWORD),
		("biSizeImage", wintypes.DWORD),
		("biXPelsPerMeter", wintypes.LONG),
		("biYPelsPerMeter", wintypes.LONG),
		("biClrUsed", wintypes.DWORD),
		("biClrImportant", wintypes.DWORD),
	]


class LOGFONT(ctypes.Structure):
	_fields_ = [
		("lfHeight", wintypes.LONG),
		("lfWidth", wintypes.LONG),
		("lfEscapement", wintypes.LONG),
		("lfOrientation", wintypes.LONG),
		("lfWeight", wintypes.LONG),
		("lfItalic", ctypes.c_ubyte),
		("lfUnderline", ctypes.c_ubyte),
		("lfStrikeOut", ctypes.c_ubyte),
		("lfCharSet", ctypes.c_ubyte),
		("lfOutPrecision", ctypes.c_ubyte),
		("lfClipPrecision", ctypes.c_ubyte),
		("lfQuality", ctypes.c_ubyte),
		("lfPitchAndFamily", ctypes.c_ubyte),
		("lfFaceName", ctypes.c_wchar * LF_FACESIZE),
	]


def RGB(r, g, b):
	return (int(r) & 0xFF) | ((int(g) & 0xFF) << 8) | ((int(b) & 0xFF) << 16)


try:
	gdi32 = ctypes.windll.gdi32
except Exception:
	gdi32 = None
