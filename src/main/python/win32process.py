"""Real pywin32 win32process compatibility layer.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

import os
import threading


def GetWindowThreadProcessId(hwnd):
	return (threading.get_ident(), os.getpid())


def GetCurrentProcessId():
	return os.getpid()


def EnumProcesses():
	return [os.getpid()]
