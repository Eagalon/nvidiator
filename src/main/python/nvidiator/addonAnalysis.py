# Nvidiator Android: a static check of an NVDA add-on package against the modules Nvidiator has.
#
# The online Add-on Store only offers add-ons whose parts can run on Android: this module reads a
# .nvda-addon package (its folders and the imports in its Python files) and says whether it would
# load and do real work here. Driver add-ons (synthesizers, braille displays, vision), app-module
# add-ons for Windows programs, and add-ons that need modules nobody has are refused; add-ons that
# lean on Windows parts Nvidiator only stub out are marked "partial". The same check runs before an
# install is confirmed, so a new package version is checked even after the store list was made.
#
# It never imports NVDA or runs add-on code - only reads files - so it is safe on a phone and in
# the offline store builder (tools/build_addon_support.py).
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.

import ast
import io
import json
import os
import sys
import zipfile

#: Folders that hold code Android cannot run: synthesizer, braille display and vision drivers, and
#: tables they use. An add-on whose point is one of these has nothing Nvidiator can run.
DRIVER_FOLDERS = ("brailleDisplayDrivers", "brailleTables", "visionProviders")

#: Windows-only standard library modules. They appear in sys.stdlib_module_names even on other
#: systems, so they must never count as "there" here.
WIN_ONLY_STDLIB = frozenset(
	"nt winreg _winreg msvcrt winsound _winapi _msi msilib _winxpgui _overlapped _winapi".split()
)

#: Top-level modules Nvidiator ships (src/main/python). The directory is scanned too, so this is
#: only the safety net for builds where the folder layout is not visible.
APP_MODULES = frozenset(
	"""
	
	
	IAccessibleHandler NVDAHelper NVDAObjects NVDAState UIAHandler addonAPIVersion addonHandler api
	appModuleHandler appModules audio audioDucking audioop autoSettingsUtils baseObject braille
	brailleInput brailleTables brailleViewer browseMode buildVersion characterProcessing compoundDocuments comtypes
	config configobj contentRecog controlTypes core cursorManager diffHandler displayModel
	documentBase documentFormatting documentNavigation documentationUtils editableText eventHandler extensionPoints fileUtils
	garbageHandler globalCommands globalPluginHandler globalVars gui hwIo inputCore keyLabels
	keyboardHandler languageHandler locationHelper logHandler mathPres mouseHandler nh3 nvidiator
	nvwave oleacc power pyaudio pyaudiowpatch pynput keyboard pyperclip pythonConsole pythoncom pywintypes
	queueHandler review sayAllHandler screenBitmap screenCapture screenExplorer scriptHandler serial
	shellapi shlobj sounddevice speech speechDictHandler speechViewer synthDriverHandler synthDrivers
	synthSettingsRing systemUtils textInfos textUtils tones touchHandler treeInterceptorHandler ui
	uiHelper utils versionInfo virtualBuffers vision visionEnhancementProviders vkCodes watchdog
	webbrowser win32api win32clipboard win32com win32con win32event win32file win32gui
	win32process win32service winAPI winBindings winConsoleHandler winGDI winInputHook winKernel
	winUser winVersion windowUtils winreg winsound wmi wx
	
	
	""".split()
)

#: The standard library as the phone has it: Chaquopy's interpreter is Python 3.13 (build.gradle),
#: and this is that interpreter's own sys.stdlib_module_names, so a module the phone does not have
#: (imp, distutils, telnetlib, ... - all removed since 3.11) is never counted as present.
_STDLIB = frozenset(('__future__', '_abc', '_aix_support', '_android_support', '_apple_support', '_ast', '_asyncio', '_bisect', '_blake2', '_bz2', '_codecs', '_codecs_cn', '_codecs_hk', '_codecs_iso2022', '_codecs_jp', '_codecs_kr', '_codecs_tw', '_collections', '_collections_abc', '_colorize', '_compat_pickle', '_compression', '_contextvars', '_csv', '_ctypes', '_curses', '_curses_panel', '_datetime', '_dbm', '_decimal', '_elementtree', '_frozen_importlib', '_frozen_importlib_external', '_functools', '_gdbm', '_hashlib', '_heapq', '_imp', '_interpchannels', '_interpqueues', '_interpreters', '_io', '_ios_support', '_json', '_locale', '_lsprof', '_lzma', '_markupbase', '_md5', '_multibytecodec', '_multiprocessing', '_opcode', '_opcode_metadata', '_operator', '_osx_support', '_overlapped', '_pickle', '_posixshmem', '_posixsubprocess', '_py_abc', '_pydatetime', '_pydecimal', '_pyio', '_pylong', '_pyrepl', '_queue', '_random', '_scproxy', '_sha1', '_sha2', '_sha3', '_signal', '_sitebuiltins', '_socket', '_sqlite3', '_sre', '_ssl', '_stat', '_statistics', '_string', '_strptime', '_struct', '_suggestions', '_symtable', '_sysconfig', '_thread', '_threading_local', '_tkinter', '_tokenize', '_tracemalloc', '_typing', '_uuid', '_warnings', '_weakref', '_weakrefset', '_winapi', '_wmi', '_zoneinfo', 'abc', 'antigravity', 'argparse', 'array', 'ast', 'asyncio', 'atexit', 'base64', 'bdb', 'binascii', 'bisect', 'builtins', 'bz2', 'cProfile', 'calendar', 'cmath', 'cmd', 'code', 'codecs', 'codeop', 'collections', 'colorsys', 'compileall', 'concurrent', 'configparser', 'contextlib', 'contextvars', 'copy', 'copyreg', 'csv', 'ctypes', 'curses', 'dataclasses', 'datetime', 'dbm', 'decimal', 'difflib', 'dis', 'doctest', 'email', 'encodings', 'ensurepip', 'enum', 'errno', 'faulthandler', 'fcntl', 'filecmp', 'fileinput', 'fnmatch', 'fractions', 'ftplib', 'functools', 'gc', 'genericpath', 'getopt', 'getpass', 'gettext', 'glob', 'graphlib', 'grp', 'gzip', 'hashlib', 'heapq', 'hmac', 'html', 'http', 'idlelib', 'imaplib', 'importlib', 'inspect', 'io', 'ipaddress', 'itertools', 'json', 'keyword', 'linecache', 'locale', 'logging', 'lzma', 'mailbox', 'marshal', 'math', 'mimetypes', 'mmap', 'modulefinder', 'msvcrt', 'multiprocessing', 'netrc', 'nt', 'ntpath', 'nturl2path', 'numbers', 'opcode', 'operator', 'optparse', 'os', 'pathlib', 'pdb', 'pickle', 'pickletools', 'pkgutil', 'platform', 'plistlib', 'poplib', 'posix', 'posixpath', 'pprint', 'profile', 'pstats', 'pty', 'pwd', 'py_compile', 'pyclbr', 'pydoc', 'pydoc_data', 'pyexpat', 'queue', 'quopri', 'random', 're', 'readline', 'reprlib', 'resource', 'rlcompleter', 'runpy', 'sched', 'secrets', 'select', 'selectors', 'shelve', 'shlex', 'shutil', 'signal', 'site', 'smtplib', 'socket', 'socketserver', 'sqlite3', 'sre_compile', 'sre_constants', 'sre_parse', 'ssl', 'stat', 'statistics', 'string', 'stringprep', 'struct', 'subprocess', 'symtable', 'sys', 'sysconfig', 'syslog', 'tabnanny', 'tarfile', 'tempfile', 'termios', 'textwrap', 'this', 'threading', 'time', 'timeit', 'tkinter', 'token', 'tokenize', 'tomllib', 'trace', 'traceback', 'tracemalloc', 'tty', 'turtle', 'turtledemo', 'types', 'typing', 'unicodedata', 'unittest', 'urllib', 'uuid', 'venv', 'warnings', 'wave', 'weakref', 'webbrowser', 'winreg', 'winsound', 'wsgiref', 'xml', 'xmlrpc', 'zipapp', 'zipfile', 'zipimport', 'zlib', 'zoneinfo'))

#: Names that mean "this module was written for another system" or "only for type checkers" when
#: found in a test.
_PLATFORM_TESTS = (
	"sys.platform",
	"platform.system",
	"platform.platform",
	"platform.win32_ver",
	"os.name",
	"TYPE_CHECKING",
)


def _appModuleNames() -> frozenset:
	"""The modules in Nvidiator's own Python folder, found from this file's position."""
	try:
		root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
		out = set(APP_MODULES)
		for entry in os.listdir(root):
			if entry.startswith((".", "_")):
				continue
			if entry.endswith(".py"):
				out.add(entry[:-3])
			elif os.path.isdir(os.path.join(root, entry)):
				out.add(entry)
		return frozenset(out)
	except OSError:
		return APP_MODULES


def _lenientRoots() -> frozenset:
	"""The stand-in roots from the compatibility layer (wx, gui, winUser, braille, ...)."""
	try:
		from nvidiator import compat

		return frozenset(compat._LENIENT_ROOTS)
	except Exception:
		return frozenset()


def _packageOwn(names: list) -> set:
	"""Top-level names the package itself provides: globalPlugins, installTasks, lib/ contents,
	other folders and root .py files."""
	out = set()
	for n in names:
		if n.startswith("lib/"):
			rest = n[4:]
			if rest.endswith(".py") and "/" not in rest:
				out.add(rest[:-3])
			elif "/" in rest:
				out.add(rest.split("/", 1)[0])
		elif "/" not in n and n.endswith(".py"):
			out.add(n[:-3])
		elif "/" in n:
			out.add(n.split("/", 1)[0])
	return out


def _scannedFiles(names: list) -> list:
	"""The package's Python files that can run on Android: the global plugins (loaded at start),
	lib/ (on the import path) and installTasks.py (run at install). App modules, overlay classes,
	build scripts and bundled test suites are never imported here, so what they import says
	nothing about whether the add-on loads - skipping them keeps working add-ons from being kept
	out for needing pytest or PyInstaller in a file that never runs."""
	out = []
	for n in names:
		if not n.endswith(".py"):
			continue
		if n == "installTasks.py" or n.startswith("globalPlugins/") or n.startswith("lib/"):
			out.append(n)
	return out


def _platformGuarded(test) -> bool:
	"""True when an `if` tests for the platform (sys.platform, os.name, ...) or for TYPE_CHECKING,
	so an import inside it never runs on the phone: a Windows-only path, or one only type
	checkers follow."""
	try:
		text = ast.unparse(test)
	except Exception:
		text = ""
	return any(t in text for t in _PLATFORM_TESTS)


def _importNames(tree) -> tuple:
	"""Top-level module names imported by a file, as (unguarded, guarded) sets. Guarded means the
	import cannot stop the add-on from loading: it sits in try/except ImportError, in a function or
	class body (it runs only when called), or under a platform test."""
	unguarded, guarded = set(), set()

	def record(name, g):
		top = name.split(".", 1)[0]
		(guarded if g else unguarded).add(top)

	def handlersCatch(node) -> bool:
		for h in node.handlers:
			t = h.type
			if t is None:
				return True
			names = []
			if isinstance(t, ast.Name):
				names = [t.id]
			elif isinstance(t, ast.Tuple):
				names = [e.id for e in t.elts if isinstance(e, ast.Name)]
			if any(n in ("ImportError", "ModuleNotFoundError", "Exception", "BaseException", "OSError") for n in names):
				return True
		return False

	def walk(node, g):
		if isinstance(node, ast.Import):
			for a in node.names:
				record(a.name, g)
			return
		if isinstance(node, ast.ImportFrom):
			if not node.level and node.module:
				record(node.module, g)  # a relative import is the package's own code
			return
		if isinstance(node, ast.Try):
			catch = handlersCatch(node)
			for s in node.body:
				walk(s, g or catch)
			for h in node.handlers:
				walk(h, True)  # the fallback path runs only after a failure
			for s in node.orelse:
				walk(s, True)
			for s in node.finalbody:
				walk(s, g)
			return
		if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
			for s in node.body:
				walk(s, True)  # runs when called, not at import time
			return
		if isinstance(node, ast.If):
			inner = g or _platformGuarded(node.test)
			for s in node.body:
				walk(s, inner)
			for s in node.orelse:
				walk(s, inner)
			return
		for child in ast.iter_child_nodes(node):
			walk(child, g)

	walk(tree, False)
	return unguarded, guarded


#: pip packages the APK itself ships (build.gradle, chaquopy.pip): real code, so an add-on that
#: imports one of them runs here just as it does on Windows.
PIP_MODULES = frozenset(
	"requests six typing_extensions numpy lxml pypdf psutil simplejson yaml "
	"idna urllib3 certifi charset_normalizer PIL markdown bs4 html5lib olefile "
	"click pygments cryptography OpenSSL h2 hpack trio "
	"chardet fontTools num2words arabic_reshaper bidi soupsieve "
	"socks monotonic mistune speech_recognition".split()
)

#: Development-only imports. NVDA does not ship these either, so a working add-on never needs one
#: at runtime; they must never keep a package out of the store.
DEV_MODULES = frozenset(
	"pytest hypothesis Cython PyInstaller setuptools wheel pip code_generators ccompiler_opt "
	"_ctypes_test mock unittest2 nose tox build test".split()
)


def _classify(name: str, own: set, app: frozenset, lenient: frozenset):
	"""What one top-level import means here: 'ok', 'lenient' (a Windows part that does nothing) or
	'missing' (the import would fail and the add-on would be turned off)."""
	if name in own:
		return "ok"
	if name in app:
		return "ok"
	if name in PIP_MODULES or name in DEV_MODULES:
		return "ok"
	if name in lenient:
		return "lenient"
	if name in _STDLIB and name not in WIN_ONLY_STDLIB:
		return "ok"
	return "missing"


def analyseBytes(data: bytes) -> dict:
	"""Checks one .nvda-addon package given as bytes. Returns JSON-ready:
	{"support": "full" | "partial" | "unsupported", "reason": str, "missing": [...], "uses": [...]}"""
	try:
		zf = zipfile.ZipFile(io.BytesIO(data))
	except (zipfile.BadZipFile, OSError) as e:
		return {"support": "unsupported", "reason": "Not an add-on package: %s" % e, "missing": [], "uses": []}
	with zf:
		names = [n for n in zf.namelist() if not n.endswith("/")]
		pyFiles = [n for n in names if n.endswith(".py")]
		# Synthesizer add-ons now run (Preferences > Speech lists them); braille and vision
		# drivers load but their output does nothing here, so they are marked partial.
		for folder in DRIVER_FOLDERS:
			if any(n.startswith(folder + "/") for n in pyFiles):
				return {
					"support": "partial",
					"reason": "Its %s driver loads, but Android has no such output." % folder,
					"missing": [],
					"uses": [folder],
				}
		# Nothing that runs: Nvidiator starts add-ons through their global plugins.
		plugins = [n for n in pyFiles if n.startswith("globalPlugins/")]
		if not plugins:
			return {
				"support": "unsupported",
				"reason": "It has no global plugin, so there is nothing for Nvidiator to run.",
				"missing": [],
				"uses": [],
			}
		own = _packageOwn(names)
		app = _appModuleNames()
		lenient = _lenientRoots()
		unguardedMissing, guardedMissing = set(), set()
		uses, partialNotes = set(), []
		parseFailed = []
		for n in _scannedFiles(names):
			try:
				source = zf.read(n).decode("utf-8", "replace")
				tree = ast.parse(source, filename=n)
			except (SyntaxError, UnicodeDecodeError, ValueError):
				parseFailed.append(n)
				continue
			ung, grd = _importNames(tree)
			if n == "installTasks.py":
				# A failing install task is logged and the install continues, so its imports are
				# never fatal.
				ung, grd = set(), ung | grd
			for name in ung:
				kind = _classify(name, own, app, lenient)
				if kind == "missing":
					unguardedMissing.add(name)
				elif kind == "lenient":
					uses.add(name)
			for name in grd:
				kind = _classify(name, own, app, lenient)
				if kind == "missing":
					guardedMissing.add(name)
				elif kind == "lenient":
					uses.add(name)
					partialNotes.append(name)
		# A plugin file that will not even parse fails as soon as the add-on loads.
		badPlugins = [n for n in parseFailed if n.startswith("globalPlugins/")]
		if badPlugins:
			return {
				"support": "unsupported",
				"reason": "It has Python code Nvidiator cannot read: %s." % badPlugins[0],
				"missing": [],
				"uses": [],
			}
		if unguardedMissing:
			return {
				"support": "unsupported",
				"reason": "It needs modules Nvidiator does not have: %s." % ", ".join(sorted(unguardedMissing)),
				"missing": sorted(unguardedMissing),
				"uses": [],
			}
		# Windows paths that skip themselves here (try/except, sys.platform tests): the add-on runs,
		# but those features stay quiet.
		if guardedMissing:
			partialNotes.extend(sorted(guardedMissing))
		# App modules and NVDA object overlays for Windows programs never run here.
		if any(n.startswith(("appModules/", "NVDAObjects/")) for n in pyFiles):
			partialNotes.append("app modules and overlays")
		if uses or partialNotes:
			return {
				"support": "partial",
				"reason": "Some parts do nothing on Android: %s."
				% ", ".join(sorted(set(partialNotes) | uses)[:8]),
				"missing": [],
				"uses": sorted(uses),
			}
		return {"support": "full", "reason": "", "missing": [], "uses": []}


def analyse(path: str) -> dict:
	"""analyseBytes for a file on disk."""
	with open(path, "rb") as f:
		return analyseBytes(f.read())


def analyseJson(path: str) -> str:
	"""analyse, as JSON, for the Java side (never raises)."""
	try:
		return json.dumps(analyse(path))
	except Exception:
		return json.dumps(
			{"support": "unsupported", "reason": "The package could not be checked.", "missing": [], "uses": []}
		)
