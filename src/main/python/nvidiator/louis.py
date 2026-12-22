"""liblouis, the braille translation library NVDA uses, reached through ctypes.

The library is built for each ABI by tools/build_liblouis_android.sh and shipped in the APK's
native library directory; its tables are packed as an asset and unpacked by
NvidiatorService.ensureLouisTables. Nothing here translates braille by itself: liblouis owns the
tables, the contraction rules and the back translation, and this module is the thin, testable
seam between it and the rest of the reader.

Part of Nvidiator Android. Covered by the GNU GPL version 2.
"""

import ctypes
import json
import os
import threading

#: The table NVDA uses for English output when the user has not chosen one.
DEFAULT_TABLE = "en-us-g2.ctb"

_lock = threading.Lock()
_lib = None
_libError = ""
_dirs = None


class LouisError(Exception):
	"""liblouis is missing or refused the request."""


def _resolveDirs():
	"""(tablesDir, libDir): where the tables and the library are.

	The environment wins, because that is how the desktop tests point at a host build. On the
	phone the service answers, because only it knows where the asset was unpacked and where
	Android put the native libraries.
	"""
	global _dirs
	if _dirs is not None:
		return _dirs
	tables = os.environ.get("LOUIS_TABLES", "")
	lib = os.environ.get("LOUIS_LIB", "")
	if not (tables and lib):
		try:
			from . import androidApi
			answer = json.loads(androidApi.louisDirs() or "{}")
		except Exception:
			answer = {}
		tables = tables or answer.get("tablesDir", "")
		lib = lib or answer.get("libDir", "")
	_dirs = (tables, lib)
	return _dirs


def _load():
	"""The loaded library, or raises LouisError with what is missing."""
	global _lib, _libError
	with _lock:
		if _lib is not None:
			return _lib
		if _libError:
			raise LouisError(_libError)
		tables, libDir = _resolveDirs()
		candidates = []
		if libDir:
			# A directory on the phone, or the library itself when a test points straight at a
			# host build.
			candidates.append(libDir if os.path.isfile(libDir) else os.path.join(libDir, "liblouis.so"))
		candidates.append("liblouis.so")
		last = ""
		for path in candidates:
			try:
				lib = ctypes.CDLL(path)
			except OSError as e:
				last = str(e)
				continue
			lib.lou_charSize.restype = ctypes.c_int
			size = int(lib.lou_charSize())
			wide = ctypes.c_uint16 if size == 2 else ctypes.c_uint32
			lib.lou_getTable.restype = ctypes.c_void_p
			lib.lou_getTable.argtypes = [ctypes.c_char_p]
			for name in ("lou_translateString", "lou_backTranslateString"):
				fn = getattr(lib, name)
				fn.restype = ctypes.c_int
				fn.argtypes = [
					ctypes.c_char_p,
					ctypes.POINTER(wide), ctypes.POINTER(ctypes.c_int),
					ctypes.POINTER(wide), ctypes.POINTER(ctypes.c_int),
					ctypes.c_char_p, ctypes.POINTER(ctypes.c_char),
					ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
					ctypes.c_int,
				]
			for name in ("lou_charToDots", "lou_dotsToChar"):
				fn = getattr(lib, name)
				fn.restype = ctypes.c_int
				fn.argtypes = [ctypes.c_char_p, ctypes.POINTER(wide), ctypes.POINTER(wide),
					ctypes.c_int, ctypes.c_int]
			lib._nvidiatorWide = wide
			# liblouis marks a braille pattern by setting the top bit of a widechar, and the bit
			# depends on how wide widechar is in this build.
			lib._nvidiatorMark = 0x8000 if size == 2 else 0x80000000
			_lib = lib
			return _lib
		_libError = ("liblouis could not be loaded (%s). Build it with "
			"tools/build_liblouis_android.sh." % (last or "no library found"))
		raise LouisError(_libError)


def available() -> bool:
	"""True when the library loads. Never raises."""
	try:
		_load()
		return True
	except LouisError:
		return False


def tablesDir() -> str:
	return _resolveDirs()[0]


def tablePath(name: str) -> str:
	"""An absolute path for a table name, so liblouis never depends on its search path."""
	if os.path.isabs(name):
		return name
	return os.path.join(tablesDir(), name)


def _checkTable(name: str) -> str:
	path = tablePath(name)
	if not os.path.isfile(path):
		raise LouisError("no braille table at %s" % path)
	return path


def _wide(lib, values):
	return (lib._nvidiatorWide * max(len(values), 1))(*values)


def _translateChars(text: str, table: str) -> list:
	"""The table's own characters for the text, which is liblouis's translateString output."""
	lib = _load()
	path = _checkTable(table)
	# Text is passed as UTF-16 code units: that is what liblouis's widechar holds in a 16-bit
	# build, and a 32-bit build takes the same values widened.
	data = text.encode("utf-16-le")
	units = [int.from_bytes(data[i:i + 2], "little") for i in range(0, len(data), 2)]
	inbuf = _wide(lib, units)
	capacity = max(len(units) * 8 + 16, 64)
	outbuf = (lib._nvidiatorWide * capacity)()
	inlen = ctypes.c_int(len(units))
	outlen = ctypes.c_int(capacity)
	ok = lib.lou_translateString(path.encode("utf-8"), inbuf, ctypes.byref(inlen), outbuf,
		ctypes.byref(outlen), None, None, None, None, 0)
	if not ok:
		raise LouisError("liblouis refused to translate %r with %s" % (text, table))
	return [int(outbuf[i]) for i in range(outlen.value)]


def _charsToDots(chars: list, table: str) -> list:
	"""The table's characters as braille patterns: 0x01 dot 1 through 0x80 dot 8."""
	lib = _load()
	path = _checkTable(table)
	inbuf = _wide(lib, chars)
	outbuf = (lib._nvidiatorWide * max(len(chars), 1))()
	ok = lib.lou_charToDots(path.encode("utf-8"), inbuf, outbuf, len(chars), 0)
	if not ok:
		raise LouisError("liblouis refused to turn %r into cells with %s" % (chars, table))
	mask = 0xFF
	return [int(outbuf[i]) & mask for i in range(len(chars))]


def _dotsToChars(cells, table: str) -> list:
	lib = _load()
	path = _checkTable(table)
	marked = [int(c) | lib._nvidiatorMark for c in cells]
	inbuf = _wide(lib, marked)
	outbuf = (lib._nvidiatorWide * max(len(marked), 1))()
	ok = lib.lou_dotsToChar(path.encode("utf-8"), inbuf, outbuf, len(marked), 0)
	if not ok:
		raise LouisError("liblouis refused to turn %r back into characters with %s"
			% (list(cells), table))
	return [int(outbuf[i]) for i in range(len(marked))]


def translate(text: str, table: str = DEFAULT_TABLE) -> list:
	"""Text to braille cells. Each cell is a dot pattern, 0x01 dot 1 through 0x80 dot 8."""
	text = text or ""
	if not text:
		return []
	return _charsToDots(_translateChars(text, table), table)


def translateToUnicode(text: str, table: str = DEFAULT_TABLE) -> str:
	"""Text to Unicode braille (U+2800 + the cell), which is what a screen can show."""
	return "".join(chr(0x2800 + c) for c in translate(text, table))


def backTranslate(cells, table: str = DEFAULT_TABLE) -> str:
	"""Braille cells back to text, for a keyboard or a display that sends cells."""
	cells = list(cells)
	if not cells:
		return ""
	lib = _load()
	path = _checkTable(table)
	chars = _dotsToChars(cells, table)
	inbuf = _wide(lib, chars)
	capacity = max(len(chars) * 8 + 16, 64)
	outbuf = (lib._nvidiatorWide * capacity)()
	inlen = ctypes.c_int(len(chars))
	outlen = ctypes.c_int(capacity)
	ok = lib.lou_backTranslateString(path.encode("utf-8"), inbuf, ctypes.byref(inlen), outbuf,
		ctypes.byref(outlen), None, None, None, None, 0)
	if not ok:
		raise LouisError("liblouis refused to back translate %r with %s" % (cells, table))
	units = [int(outbuf[i]) for i in range(outlen.value)]
	data = b"".join(u.to_bytes(2, "little") for u in units)
	return data.decode("utf-16-le", "replace")


def cellsFromCsv(text: str) -> list:
	"""The braille keyboard sends its cells as "19,17,7": parse that into a list of dot patterns.
	A cell that is not a number is dropped rather than guessed at."""
	out = []
	for part in str(text or "").split(","):
		part = part.strip()
		if not part:
			continue
		try:
			out.append(int(part) & 0xFF)
		except ValueError:
			continue
	return out


def tables() -> list:
	"""The table names shipped with this build, sorted. Empty when the tables are missing."""
	root = tablesDir()
	try:
		return sorted(n for n in os.listdir(root) if n.endswith((".ctb", ".utb")))
	except OSError:
		return []
