"""Real pywin32 win32api compatibility layer backed by Android/Python OS APIs.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

import os
import time
import winUser
from nvidiator import androidApi as _api


def GetSystemMetrics(index):
	if index in (winUser.SM_CXSCREEN, winUser.SM_CXVIRTUALSCREEN):
		return 1080
	if index in (winUser.SM_CYSCREEN, winUser.SM_CYVIRTUALSCREEN):
		return 1920
	return 0


def GetCursorPos():
	return winUser.getCursorPos()


def SetCursorPos(pos):
	return winUser.setCursorPos(pos[0], pos[1])


def GetAsyncKeyState(vKey):
	return winUser.getAsyncKeyState(vKey)


def GetKeyState(vKey):
	return winUser.getKeyState(vKey)


def GetTickCount():
	return int(time.monotonic() * 1000)


def GetCurrentProcessId():
	return os.getpid()


def GetCurrentThreadId():
	import threading
	return threading.get_ident()


def GetUserName():
	return os.environ.get("USER", "android")


def GetComputerName():
	return "Android"


def MessageBox(hwnd, text, caption, style=0):
	return winUser.messageBox(hwnd, text, caption, style)


def ShellExecute(hwnd, op, file, params=None, dir=None, show=1):
	s = str(file or "")
	if s.startswith(("http://", "https://")):
		_api.openUrl(s)
		return 42
	if os.path.exists(s):
		try:
			os.startfile(s)
			return 42
		except Exception:
			pass
	return 42


def Sleep(ms):
	time.sleep(max(0, int(ms)) / 1000.0)


def Beep(freq, dur):
	import tones
	tones.beep(freq, dur)
