# Nvidiator Android: Windows API look-alikes with real answers from the phone.
# Used by winKernel, winsound, winUser and ctypes.windll for add-ons.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
import ctypes
import datetime
import os
import platform
import threading
import time

# ---- power ----------------------------------------------------------------------------------


class SYSTEM_POWER_STATUS(ctypes.Structure):
	_fields_ = [
		("ACLineStatus", ctypes.c_byte),
		("BatteryFlag", ctypes.c_byte),
		("BatteryLifePercent", ctypes.c_byte),
		("SystemStatusFlag", ctypes.c_byte),
		("BatteryLifeTime", ctypes.c_ulong),
		("BatteryFullLifeTime", ctypes.c_ulong),
	]


class SYSTEMTIME(ctypes.Structure):
	_fields_ = [
		("wYear", ctypes.c_ushort),
		("wMonth", ctypes.c_ushort),
		("wDayOfWeek", ctypes.c_ushort),
		("wDay", ctypes.c_ushort),
		("wHour", ctypes.c_ushort),
		("wMinute", ctypes.c_ushort),
		("wSecond", ctypes.c_ushort),
		("wMilliseconds", ctypes.c_ushort),
	]


class MEMORYSTATUSEX(ctypes.Structure):
	_fields_ = [
		("dwLength", ctypes.c_uint32),
		("dwMemoryLoad", ctypes.c_uint32),
		("ullTotalPhys", ctypes.c_uint64),
		("ullAvailPhys", ctypes.c_uint64),
		("ullTotalPageFile", ctypes.c_uint64),
		("ullAvailPageFile", ctypes.c_uint64),
		("ullTotalVirtual", ctypes.c_uint64),
		("ullAvailVirtual", ctypes.c_uint64),
		("ullAvailExtendedVirtual", ctypes.c_uint64),
	]


def batteryInfo() -> dict:
	"""The phone's battery from Android's BatteryManager. {} when it cannot be read."""
	try:
		from nvidiator import androidApi

		return androidApi.battery() or {}
	except Exception:
		return {}


def _setField(struct, name, value):
	"""Sets one field on a ctypes struct, or on any look-alike object an add-on declared."""
	try:
		setattr(struct, name, value)
	except Exception:
		pass


def _isSignedByteField(struct, name):
	for fname, ftype in getattr(type(struct), "_fields_", ()):
		if fname == name:
			return ftype is ctypes.c_byte
	return False


def powerValues(info=None) -> dict:
	"""The SYSTEM_POWER_STATUS numbers. ACLineStatus 1 = on mains, 0 = on battery, 255 = unknown.
	BatteryFlag bits: 1 high, 2 low, 4 critical, 8 charging, 128 no battery, 255 unknown.
	BatteryLifePercent 0-100, 255 unknown."""
	info = batteryInfo() if info is None else info
	if not info:
		return dict(ACLineStatus=255, BatteryFlag=255, BatteryLifePercent=255, SystemStatusFlag=0,
			BatteryLifeTime=0xFFFFFFFF, BatteryFullLifeTime=0xFFFFFFFF)
	percent = max(0, min(100, int(info.get("percent", 0))))
	# Android BatteryManager status: 2 charging, 5 full, 3 discharging, 4 not charging
	status = int(info.get("status", 0))
	plugged = bool(info.get("plugged", False))
	charging = bool(info.get("charging", False)) or status == 2 or (plugged and status != 5)
	flag = 0
	if percent > 66:
		flag |= 1
	if percent < 33:
		flag |= 2
	if percent < 5:
		flag |= 4
	if charging:
		flag |= 8
	life = 0xFFFFFFFF
	cur = int(info.get("currentNowUa", 0) or 0)
	counter = int(info.get("chargeCounterUah", 0) or 0)
	if not plugged and cur and counter:
		# microamp-hours / microamps = hours
		life = int(abs(counter / float(cur)) * 3600)
	return dict(ACLineStatus=1 if plugged else 0, BatteryFlag=flag, BatteryLifePercent=percent,
		SystemStatusFlag=0, BatteryLifeTime=life, BatteryFullLifeTime=0xFFFFFFFF)


def fillPowerStatus(struct) -> bool:
	"""Fills a SYSTEM_POWER_STATUS struct (the add-on's own or ours; byref or pointer too)."""
	target = getattr(struct, "_obj", struct)  # byref() result keeps the struct in _obj
	vals = powerValues()
	for k, v in vals.items():
		if k in ("BatteryLifeTime", "BatteryFullLifeTime"):
			_setField(target, k, v)
		elif _isSignedByteField(target, k):
			_setField(target, k, v if v < 128 else v - 256)  # c_byte is signed
		else:
			_setField(target, k, v)
	return True


# ---- sound ----------------------------------------------------------------------------------

SND_SYNC = 0x0
SND_ASYNC = 0x1
SND_NODEFAULT = 0x2
SND_MEMORY = 0x4
SND_LOOP = 0x8
SND_NOSTOP = 0x10
SND_NOWAIT = 0x2000
SND_ALIAS = 0x10000
SND_FILENAME = 0x20000
SND_PURGE = 0x40
SND_APPLICATION = 0x80
MB_ICONASTERISK = 0x40
MB_ICONEXCLAMATION = 0x30
MB_ICONHAND = 0x10
MB_ICONQUESTION = 0x20
MB_OK = 0x0

_ALIAS_TO_NAME = {
	"SystemAsterisk": "waves\\\\suggestionsOpened.wav",
	"SystemExclamation": "waves\\\\textError.wav",
	"SystemHand": "waves\\\\error.wav",
	"SystemQuestion": "waves\\\\suggestionsOpened.wav",
	"SystemDefault": "waves\\\\suggestionsOpened.wav",
}


def beep(frequency: int, duration: int) -> None:
	"""Plays a tone of the given pitch (Hz) for the given time (ms)."""
	frequency = int(frequency)
	duration = int(duration)
	if not 37 <= frequency <= 32767:
		raise ValueError("frequency must be in 37 thru 32767")
	from nvidiator import androidApi

	androidApi._beep(frequency, duration)


def playSound(sound, flags=0) -> None:
	"""winsound.PlaySound with real playback: a file name (SND_FILENAME), the bytes of a wav
	(SND_MEMORY), a sound alias (SND_ALIAS). SND_ASYNC plays on a worker thread, SND_LOOP repeats
	until PlaySound(None) or SND_PURGE, SND_NOSTOP refuses when a sound is playing. The wave is read
	here (8/16/24/32-bit, float, mono, stereo, any rate) and played by an Android AudioTrack."""
	import nvwave
	from nvidiator import androidApi

	flags = int(flags or 0)
	if sound is None or flags & SND_PURGE:
		nvwave.stopAll("winsound")
		return
	if flags & SND_NOSTOP and nvwave.isPlaying("winsound"):
		raise RuntimeError("Failed to play sound")
	if flags & SND_LOOP and not flags & SND_ASYNC:
		raise RuntimeError("SND_LOOP requires SND_ASYNC")
	if flags & SND_MEMORY and flags & SND_ASYNC:
		raise RuntimeError("Cannot play asynchronously from memory")
	# a new sound replaces the one before it, as on Windows
	nvwave.stopAll("winsound")
	asynchronous = bool(flags & SND_ASYNC)
	loop = bool(flags & SND_LOOP)
	if flags & SND_MEMORY or isinstance(sound, (bytes, bytearray)):
		source = bytes(sound)
	else:
		text = str(sound)
		if flags & SND_ALIAS or (text in _ALIAS_TO_NAME and not os.path.isfile(text)):
			androidApi._playWaveFile(_ALIAS_TO_NAME.get(text, "waves\\\\suggestionsOpened.wav"))
			return
		source = text if os.path.isfile(text) else text.replace("\\", "/")
		if not os.path.isfile(source):
			if not flags & SND_NODEFAULT:
				androidApi._playWaveFile("waves\\\\suggestionsOpened.wav")
				return
			raise RuntimeError("Failed to play sound")
	try:
		pcm, ch, rate = nvwave.readWave(source)
	except nvwave.SoundLoadError as e:
		if isinstance(source, str):
			androidApi.playFile(source)
			return
		raise RuntimeError(str(e))
	nvwave.playPcm(pcm, ch, rate, 1.0, 1.0, asynchronous, loop, False, "winsound")


def messageBeep(kind=0) -> None:
	kind = int(kind or 0)
	name = {0x10: "SystemHand", 0x30: "SystemExclamation", 0x40: "SystemAsterisk", 0x20: "SystemQuestion"}.get(kind, "SystemDefault")
	# Windows' MessageBeep never raises: a sound that cannot play must not stop an add-on.
	try:
		playSound(name, SND_ALIAS)
	except Exception:
		pass


# ---- time, date, memory, disk and locale ----------------------------------------------------


def tickCount() -> int:
	return int(time.monotonic() * 1000) & 0xFFFFFFFF


def tickCount64() -> int:
	return int(time.monotonic() * 1000)


def _dtFromSystemTime(st, utc=False):
	if st is None:
		return datetime.datetime.now(datetime.timezone.utc) if utc else datetime.datetime.now()
	if isinstance(st, datetime.datetime):
		return st
	if isinstance(st, datetime.date):
		return datetime.datetime(st.year, st.month, st.day)
	target = getattr(st, "_obj", st)
	try:
		return datetime.datetime(
			int(getattr(target, "wYear", 2026) or 2026),
			max(1, min(12, int(getattr(target, "wMonth", 1) or 1))),
			max(1, min(31, int(getattr(target, "wDay", 1) or 1))),
			max(0, min(23, int(getattr(target, "wHour", 0) or 0))),
			max(0, min(59, int(getattr(target, "wMinute", 0) or 0))),
			max(0, min(59, int(getattr(target, "wSecond", 0) or 0))),
			max(0, min(999, int(getattr(target, "wMilliseconds", 0) or 0))) * 1000,
		)
	except Exception:
		return datetime.datetime.now(datetime.timezone.utc) if utc else datetime.datetime.now()


def _fillSystemTime(st, utc=False):
	if st is None:
		return 0
	target = getattr(st, "_obj", st)
	now = datetime.datetime.now(datetime.timezone.utc) if utc else datetime.datetime.now()
	_setField(target, "wYear", now.year)
	_setField(target, "wMonth", now.month)
	_setField(target, "wDayOfWeek", (now.weekday() + 1) % 7)  # Windows: Sunday = 0
	_setField(target, "wDay", now.day)
	_setField(target, "wHour", now.hour)
	_setField(target, "wMinute", now.minute)
	_setField(target, "wSecond", now.second)
	_setField(target, "wMilliseconds", now.microsecond // 1000)
	return 1


def _winFormatToStrftime(fmt: str, dt: datetime.datetime) -> str:
	"""Converts a Windows GetTimeFormat/GetDateFormat picture string into formatted text."""
	if not fmt:
		return ""
	out = []
	i = 0
	n = len(fmt)
	while i < n:
		ch = fmt[i]
		if ch == "'":
			# Quoted literal
			j = i + 1
			while j < n:
				if fmt[j] == "'":
					if j + 1 < n and fmt[j + 1] == "'":
						out.append("'")
						j += 2
						continue
					j += 1
					break
				out.append(fmt[j])
				j += 1
			i = j
			continue
		# Count run of identical token characters
		j = i
		while j < n and fmt[j] == ch:
			j += 1
		run = fmt[i:j]
		if run == "yyyy":
			out.append(dt.strftime("%Y"))
		elif run == "yy":
			out.append(dt.strftime("%y"))
		elif run == "MMMM":
			out.append(dt.strftime("%B"))
		elif run == "MMM":
			out.append(dt.strftime("%b"))
		elif run == "MM":
			out.append(f"{dt.month:02d}")
		elif run == "M":
			out.append(str(dt.month))
		elif run == "dddd":
			out.append(dt.strftime("%A"))
		elif run == "ddd":
			out.append(dt.strftime("%a"))
		elif run == "dd":
			out.append(f"{dt.day:02d}")
		elif run == "d":
			out.append(str(dt.day))
		elif run == "HH":
			out.append(f"{dt.hour:02d}")
		elif run == "H":
			out.append(str(dt.hour))
		elif run == "hh":
			h12 = dt.hour % 12 or 12
			out.append(f"{h12:02d}")
		elif run == "h":
			out.append(str(dt.hour % 12 or 12))
		elif run == "mm":
			out.append(f"{dt.minute:02d}")
		elif run == "m":
			out.append(str(dt.minute))
		elif run == "ss":
			out.append(f"{dt.second:02d}")
		elif run == "s":
			out.append(str(dt.second))
		elif run == "tt":
			out.append("AM" if dt.hour < 12 else "PM")
		elif run == "t":
			out.append("A" if dt.hour < 12 else "P")
		else:
			out.append(run)
		i = j
	return "".join(out)


def formatTime(locale=None, flags=0, st=None, fmt=None) -> str:
	dt = _dtFromSystemTime(st)
	if fmt:
		return _winFormatToStrftime(str(fmt), dt)
	noSec = bool(int(flags or 0) & 0x00000002)  # TIME_NOSECONDS
	force24 = bool(int(flags or 0) & 0x00000008)  # TIME_FORCE24HOURFORMAT
	if force24:
		return dt.strftime("%H:%M" if noSec else "%H:%M:%S")
	h12 = dt.hour % 12 or 12
	ampm = "AM" if dt.hour < 12 else "PM"
	if noSec:
		return f"{h12}:{dt.minute:02d} {ampm}"
	return f"{h12}:{dt.minute:02d}:{dt.second:02d} {ampm}"


def formatDate(locale=None, flags=0, st=None, fmt=None) -> str:
	dt = _dtFromSystemTime(st)
	if fmt:
		return _winFormatToStrftime(str(fmt), dt)
	longDate = bool(int(flags or 0) & 0x00000002)  # DATE_LONGDATE
	if longDate:
		return dt.strftime("%A, %B ") + str(dt.day) + dt.strftime(", %Y")
	return f"{dt.month}/{dt.day}/{dt.year}"


def _writeOutBuffer(buf, cch, text: str) -> int:
	if buf is None or int(cch or 0) <= 0:
		return len(text) + 1
	maxLen = int(cch) - 1
	trimmed = text[:maxLen]
	try:
		if hasattr(buf, "value"):
			buf.value = trimmed
		elif isinstance(buf, ctypes.Array):
			for i, ch in enumerate(trimmed):
				buf[i] = ch
			if len(trimmed) < len(buf):
				buf[len(trimmed)] = "\0"
	except Exception:
		pass
	return len(trimmed) + 1


def _fillMemoryStatusEx(struct) -> int:
	if struct is None:
		return 0
	target = getattr(struct, "_obj", struct)
	info = {}
	try:
		with open("/proc/meminfo", encoding="utf-8") as f:
			for line in f:
				k, _, v = line.partition(":")
				parts = v.strip().split()
				if parts and parts[0].isdigit():
					info[k] = int(parts[0]) * 1024
	except Exception:
		pass
	total = info.get("MemTotal", 0)
	avail = info.get("MemAvailable", info.get("MemFree", 0))
	swapTotal = info.get("SwapTotal", 0)
	swapFree = info.get("SwapFree", 0)
	load = int(round((total - avail) * 100.0 / total)) if total else 0
	_setField(target, "dwMemoryLoad", load)
	_setField(target, "ullTotalPhys", total)
	_setField(target, "ullAvailPhys", avail)
	_setField(target, "ullTotalPageFile", total + swapTotal)
	_setField(target, "ullAvailPageFile", avail + swapFree)
	_setField(target, "ullTotalVirtual", total)
	_setField(target, "ullAvailVirtual", avail)
	_setField(target, "ullAvailExtendedVirtual", 0)
	return 1


def _diskFreeSpaceEx(path, freeAvail=None, totalBytes=None, totalFree=None) -> int:
	try:
		p = str(path or "/")
		if not os.path.exists(p):
			p = "/"
		st = os.statvfs(p)
		avail = st.f_bavail * st.f_frsize
		total = st.f_blocks * st.f_frsize
		free = st.f_bfree * st.f_frsize
		for ptr, val in ((freeAvail, avail), (totalBytes, total), (totalFree, free)):
			if ptr is not None:
				t = getattr(ptr, "_obj", ptr)
				_setField(t, "value", val)
		return 1
	except Exception:
		return 0


def _localeName() -> str:
	try:
		import languageHandler

		return (languageHandler.getLanguage() or "en_US").replace("_", "-")
	except Exception:
		return "en-US"


# ---- kernel32, user32, winmm, shell32, powrprof, psapi --------------------------------------

_clipSeq = [1]

_lockStates = {0x14: 0, 0x90: 0, 0x91: 0}  # VK_CAPITAL, VK_NUMLOCK, VK_SCROLL


def setLockState(caps=None, num=None, scroll=None):
	if caps is not None:
		_lockStates[0x14] = 1 if caps else 0
	if num is not None:
		_lockStates[0x90] = 1 if num else 0
	if scroll is not None:
		_lockStates[0x91] = 1 if scroll else 0
	return dict(_lockStates)


def getKeyState(vk):
	try:
		v = int(vk)
	except Exception:
		return 0
	return _lockStates.get(v, 0)

_waveVol = [0xFFFFFFFF]


def _setThreadPriority(priority):
	try:
		p = int(priority)
		if p < 0:
			import os
			if hasattr(os, "nice"):
				try:
					os.nice(1)
				except OSError:
					pass
	except Exception:
		pass
	return 1


def kernel32Function(name):
	"""A real implementation for a kernel32 function, or None."""
	table = {
		"GetCurrentThread": lambda: -2,
		"GetCurrentProcess": lambda: -1,
		"GetCurrentThreadId": lambda: __import__("threading").get_ident() & 0xFFFFFFFF,
		"GetCurrentProcessId": lambda: __import__("os").getpid(),
		"SetThreadPriority": lambda hThread=-2, nPriority=0: _setThreadPriority(nPriority),
		"GetThreadPriority": lambda hThread=-2: 0,
		"SetPriorityClass": lambda hProcess=-1, dwPriorityClass=0x20: 1,
		"GetPriorityClass": lambda hProcess=-1: 0x20,
		"GetSystemPowerStatus": lambda s=None: int(fillPowerStatus(s)) if s is not None else 0,
		"GlobalMemoryStatusEx": lambda s=None: _fillMemoryStatusEx(s),
		"GetDiskFreeSpaceExW": lambda p="/", a=None, t=None, f=None: _diskFreeSpaceEx(p, a, t, f),
		"GetDiskFreeSpaceExA": lambda p="/", a=None, t=None, f=None: _diskFreeSpaceEx(p, a, t, f),
		"GetSystemTime": lambda st=None: _fillSystemTime(st, utc=True),
		"GetLocalTime": lambda st=None: _fillSystemTime(st, utc=False),
		"GetTimeFormatEx": lambda loc=None, fl=0, st=None, fmt=None, buf=None, cch=0: _writeOutBuffer(buf, cch, formatTime(loc, fl, st, fmt)),
		"GetTimeFormatW": lambda loc=0, fl=0, st=None, fmt=None, buf=None, cch=0: _writeOutBuffer(buf, cch, formatTime(loc, fl, st, fmt)),
		"GetDateFormatEx": lambda loc=None, fl=0, st=None, fmt=None, buf=None, cch=0, cal=None: _writeOutBuffer(buf, cch, formatDate(loc, fl, st, fmt)),
		"GetDateFormatW": lambda loc=0, fl=0, st=None, fmt=None, buf=None, cch=0: _writeOutBuffer(buf, cch, formatDate(loc, fl, st, fmt)),
		"Beep": lambda f=800, d=100: (beep(f, d), 1)[1],
		"GetTickCount": lambda: tickCount(),
		"GetTickCount64": lambda: tickCount64(),
		"Sleep": lambda ms=0: time.sleep(max(0, int(ms)) / 1000.0),
		"GetCurrentProcessId": lambda: os.getpid(),
		"GetCurrentThreadId": lambda: threading.get_ident() & 0xFFFFFFFF,
		"GetLastError": lambda: 0,
		"SetLastError": lambda c=0: None,
		"GetUserDefaultUILanguage": lambda: 0x0409,
		"GetUserDefaultLCID": lambda: 0x0409,
		"GetSystemDefaultLCID": lambda: 0x0409,
		"GetUserDefaultLocaleName": lambda buf=None, cch=0: _writeOutBuffer(buf, cch, _localeName()),
		"GetLocaleInfoW": lambda lcid=0, lctype=0, buf=None, cch=0: _writeOutBuffer(buf, cch, _localeName()),
		"GetLocaleInfoEx": lambda loc=None, lctype=0, buf=None, cch=0: _writeOutBuffer(buf, cch, _localeName()),
		"GetComputerNameW": lambda buf=None, size=None: _writeOutBuffer(buf, getattr(getattr(size, "_obj", size), "value", 64), platform.node() or "Android"),
		"GetEnvironmentVariableW": lambda k="", buf=None, cch=0: _writeOutBuffer(buf, cch, os.environ.get(str(k), "")),
		"GetFileAttributesW": lambda p="": (0x10 if os.path.isdir(str(p)) else 0x80) if os.path.exists(str(p)) else 0xFFFFFFFF,
		"GetACP": lambda: 65001,
		"GetOEMCP": lambda: 65001,
		"CloseHandle": lambda h=0: 1,
		"CreateMutexW": lambda *a: 1,
		"ReleaseMutex": lambda h=0: 1,
		"SetThreadExecutionState": lambda fl=0: int(fl or 0x80000000),
		"GetModuleHandleW": lambda n=None: 1,
		"GetModuleHandleA": lambda n=None: 1,
		"IsWow64Process": lambda *a: 0,
		"QueryPerformanceCounter": lambda p=None: _setCounter(p),
		"QueryPerformanceFrequency": lambda p=None: _setFreq(p),
		"GetSystemInfo": lambda si=None: _fillSystemInfo(si),
		"GetNativeSystemInfo": lambda si=None: _fillSystemInfo(si),
	}
	return table.get(name)


def _fillSystemInfo(si):
	if si is None:
		return None
	target = getattr(si, "_obj", si)
	_setField(target, "dwNumberOfProcessors", os.cpu_count() or 1)
	_setField(target, "dwPageSize", 4096)
	return None


def _setCounter(p):
	try:
		target = getattr(p, "_obj", p)
		target.value = time.perf_counter_ns()
	except Exception:
		pass
	return 1


def _setFreq(p):
	try:
		target = getattr(p, "_obj", p)
		target.value = 1000000000
	except Exception:
		pass
	return 1


def _foregroundTitle() -> str:
	try:
		from nvidiator import androidApi

		fg = androidApi.getForegroundObject()
		return str(getattr(fg, "name", "") or "")
	except Exception:
		return ""


def _setClip(fmt=13, data=None):
	try:
		from nvidiator import androidApi

		if isinstance(data, (bytes, bytearray)):
			text = bytes(data).decode("utf-8", "replace")
		elif hasattr(data, "value"):
			text = str(data.value or "")
		else:
			text = str(data or "")
		androidApi.copyToClip(text)
		_clipSeq[0] += 1
		return 1
	except Exception:
		return 0


def _msgBox(hwnd=0, text="", caption="", flags=0):
	try:
		import wx

		return int(wx.MessageBox(str(text or ""), str(caption or ""), int(flags or 0)))
	except Exception:
		return 1


def user32Function(name):
	table = {
		"MessageBeep": lambda k=0: (messageBeep(k), 1)[1],
		"MessageBoxW": _msgBox,
		"MessageBoxA": _msgBox,
		"GetSystemMetrics": lambda i=0: _metric(i),
		"GetForegroundWindow": lambda: 1,
		"GetActiveWindow": lambda: 1,
		"GetDesktopWindow": lambda: 1,
		"GetWindowTextW": lambda h=0, buf=None, cch=0: _writeOutBuffer(buf, cch, _foregroundTitle()) - 1,
		"GetWindowTextLengthW": lambda h=0: len(_foregroundTitle()),
		"IsWindow": lambda h=0: 1 if h else 0,
		"IsWindowVisible": lambda h=0: 1 if h else 0,
		"GetKeyState": getKeyState,
		"GetAsyncKeyState": getKeyState,
		"GetAsyncKeyState": lambda k=0: 0,
		"GetKeyboardLayout": lambda t=0: 0x04090409,
		"GetDoubleClickTime": lambda: 500,
		"GetClipboardSequenceNumber": lambda: _clipSeq[0],
		"SetClipboardData": _setClip,
		"GetCursorPos": lambda pt=None: _fillCursorPos(pt),
	}
	return table.get(name)


def _fillCursorPos(pt):
	if pt is None:
		return 0
	target = getattr(pt, "_obj", pt)
	try:
		from nvidiator import androidApi

		b = androidApi.focusBounds()
		_setField(target, "x", int(b.get("left", 0) + b.get("width", 0) // 2))
		_setField(target, "y", int(b.get("top", 0) + b.get("height", 0) // 2))
	except Exception:
		_setField(target, "x", 0)
		_setField(target, "y", 0)
	return 1



# ---- winmm waveIn* real microphone recording backed by Android AudioRecord (for AI Voice Dictation, etc.) ----

_waveInLock = threading.RLock()
_waveInDevices = {}  # handle_int -> dict(micHandle, rate, ch, bits, running, queue, thread)
_waveInNextHandle = [0x4100]

_WHDR_DONE = 0x00000001
_WHDR_PREPARED = 0x00000002
_WHDR_INQUEUE = 0x00000010


def _waveInHandleInt(h):
	if h is None:
		return 0
	if hasattr(h, "value"):
		return int(h.value or 0)
	try:
		return int(h)
	except Exception:
		return 0


def _waveInGetNumDevs():
	try:
		from nvidiator import androidApi
		return 1 if androidApi.micAvailable() else 0
	except Exception:
		return 1


def _waveInOpen(phwi, uDeviceID, pwfx, dwCallback=0, dwInstance=0, fdwOpen=0):
	try:
		rate, ch, bits = 16000, 1, 16
		if pwfx:
			try:
				fmt = pwfx.contents if hasattr(pwfx, "contents") else pwfx
				rate = int(getattr(fmt, "nSamplesPerSec", 16000) or 16000)
				ch = int(getattr(fmt, "nChannels", 1) or 1)
				bits = int(getattr(fmt, "wBitsPerSample", 16) or 16)
			except Exception:
				pass
		from nvidiator import androidApi
		mic_h = androidApi.micOpen(rate, ch)
		if mic_h < 0:
			return 6  # MMSYSERR_NODRIVER
		with _waveInLock:
			h = _waveInNextHandle[0]
			_waveInNextHandle[0] += 1
			_waveInDevices[h] = {
				"mic": mic_h,
				"rate": rate,
				"ch": ch,
				"bits": bits,
				"running": False,
				"stopEvt": threading.Event(),
				"queue": [],
				"thread": None,
			}
		if phwi is not None:
			try:
				if hasattr(phwi, "_obj"):
					phwi._obj.value = h
				elif hasattr(phwi, "contents"):
					phwi.contents.value = h
			except Exception:
				pass
		return 0
	except Exception:
		return 6


def _waveInPrepareHeader(hwi, pwh, cbwh):
	try:
		hdr = pwh._obj if hasattr(pwh, "_obj") else (pwh.contents if hasattr(pwh, "contents") else pwh)
		hdr.dwFlags = int(getattr(hdr, "dwFlags", 0)) | _WHDR_PREPARED
		return 0
	except Exception:
		return 0


def _waveInUnprepareHeader(hwi, pwh, cbwh):
	try:
		hdr = pwh._obj if hasattr(pwh, "_obj") else (pwh.contents if hasattr(pwh, "contents") else pwh)
		hdr.dwFlags = int(getattr(hdr, "dwFlags", 0)) & ~_WHDR_PREPARED
		return 0
	except Exception:
		return 0


def _waveInAddBuffer(hwi, pwh, cbwh):
	h = _waveInHandleInt(hwi)
	with _waveInLock:
		dev = _waveInDevices.get(h)
		if not dev:
			return 5  # MMSYSERR_INVALHANDLE
		hdr = pwh._obj if hasattr(pwh, "_obj") else (pwh.contents if hasattr(pwh, "contents") else pwh)
		hdr.dwBytesRecorded = 0
		hdr.dwFlags = (int(getattr(hdr, "dwFlags", 0)) & ~_WHDR_DONE) | _WHDR_INQUEUE
		dev["queue"].append(hdr)
	return 0


def _waveInReaderLoop(h):
	from nvidiator import androidApi
	while True:
		with _waveInLock:
			dev = _waveInDevices.get(h)
			if not dev or not dev["running"] or dev["stopEvt"].is_set():
				return
			hdr = dev["queue"].pop(0) if dev["queue"] else None
			mic_h = dev["mic"]
		if hdr is None:
			time.sleep(0.02)
			continue
		try:
			buf_len = int(getattr(hdr, "dwBufferLength", 0) or 0)
			lp_data = int(getattr(hdr, "lpData", 0) or 0)
			if buf_len > 0 and lp_data:
				data = androidApi.micRead(mic_h, buf_len) or b""
				if data:
					n = min(len(data), buf_len)
					ctypes.memmove(lp_data, data, n)
					hdr.dwBytesRecorded = n
				else:
					hdr.dwBytesRecorded = 0
					time.sleep(0.02)
			hdr.dwFlags = (int(getattr(hdr, "dwFlags", 0)) & ~_WHDR_INQUEUE) | _WHDR_DONE
		except Exception:
			try:
				hdr.dwFlags = (int(getattr(hdr, "dwFlags", 0)) & ~_WHDR_INQUEUE) | _WHDR_DONE
			except Exception:
				pass
			time.sleep(0.02)


def _waveInStart(hwi):
	h = _waveInHandleInt(hwi)
	with _waveInLock:
		dev = _waveInDevices.get(h)
		if not dev:
			return 5
		if dev["running"]:
			return 0
		dev["running"] = True
		dev["stopEvt"].clear()
		t = threading.Thread(target=_waveInReaderLoop, args=(h,), daemon=True, name=f"winmm-waveIn-{h}")
		dev["thread"] = t
		t.start()
	return 0


def _waveInStop(hwi):
	h = _waveInHandleInt(hwi)
	with _waveInLock:
		dev = _waveInDevices.get(h)
		if not dev:
			return 0
		dev["running"] = False
		dev["stopEvt"].set()
		t = dev.get("thread")
	if t is not None and t.is_alive():
		t.join(timeout=0.5)
	return 0


def _waveInReset(hwi):
	_waveInStop(hwi)
	h = _waveInHandleInt(hwi)
	with _waveInLock:
		dev = _waveInDevices.get(h)
		if dev:
			while dev["queue"]:
				hdr = dev["queue"].pop(0)
				try:
					hdr.dwFlags = (int(getattr(hdr, "dwFlags", 0)) & ~_WHDR_INQUEUE) | _WHDR_DONE
				except Exception:
					pass
	return 0


def _waveInClose(hwi):
	_waveInReset(hwi)
	h = _waveInHandleInt(hwi)
	with _waveInLock:
		dev = _waveInDevices.pop(h, None)
	if dev:
		try:
			from nvidiator import androidApi
			androidApi.micClose(dev["mic"])
		except Exception:
			pass
	return 0


def winmmFunction(name):
	table = {
		"PlaySoundW": lambda s=None, h=0, fl=0: (playSound(s, fl), 1)[1],
		"PlaySoundA": lambda s=None, h=0, fl=0: (playSound(s, fl), 1)[1],
		"sndPlaySoundW": lambda s=None, fl=0: (playSound(s, fl), 1)[1],
		"sndPlaySoundA": lambda s=None, fl=0: (playSound(s, fl), 1)[1],
		"waveInGetNumDevs": _waveInGetNumDevs,
		"waveInOpen": _waveInOpen,
		"waveInPrepareHeader": _waveInPrepareHeader,
		"waveInUnprepareHeader": _waveInUnprepareHeader,
		"waveInAddBuffer": _waveInAddBuffer,
		"waveInStart": _waveInStart,
		"waveInStop": _waveInStop,
		"waveInReset": _waveInReset,
		"waveInClose": _waveInClose,
		"timeGetTime": lambda: tickCount(),
		"waveOutGetNumDevs": lambda: 1,
		"waveOutGetVolume": lambda h=0, pv=None: (_setField(getattr(pv, "_obj", pv), "value", _waveVol[0]), 0)[1],
		"waveOutSetVolume": lambda h=0, v=0xFFFFFFFF: (_waveVol.__setitem__(0, int(v)), 0)[1],
	}
	return table.get(name)


def _shellExecute(hwnd=0, op="open", file="", params="", directory="", show=1):
	target = str(file or "").strip()
	if not target:
		return 32
	try:
		if target.startswith(("http://", "https://", "mailto:", "tel:")):
			import webbrowser

			webbrowser.open(target)
			return 42
		from nvidiator import androidApi

		androidApi.openPath(target)
		return 42
	except Exception:
		return 32


def shell32Function(name):
	table = {
		"ShellExecuteW": _shellExecute,
		"ShellExecuteA": _shellExecute,
		"SHGetFolderPathW": lambda hwnd=0, csidl=0, token=0, flags=0, buf=None: (_writeOutBuffer(buf, 260, os.environ.get("APPDATA", "/tmp")), 0)[1],
	}
	return table.get(name)


def powrprofFunction(name):
	table = {
		"PowerDeterminePlatformRole": lambda: 2,  # PlatformRoleMobile
		"PowerDeterminePlatformRoleEx": lambda ver=0: 2,
	}
	return table.get(name)


def _metric(i):
	try:
		from nvidiator import androidApi

		w, h = androidApi.screenSize()
		if i == 0:
			return int(w)
		if i == 1:
			return int(h)
	except Exception:
		pass
	return 0
