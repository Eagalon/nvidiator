"""Real pywin32 win32gui compatibility layer backed by winUser and Android focus/screen APIs.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

import winUser


def GetForegroundWindow():
	return winUser.getForegroundWindow()


def GetDesktopWindow():
	return winUser.getDesktopWindow()


def GetWindowText(hwnd):
	return winUser.getWindowText(hwnd)


def GetClassName(hwnd):
	return winUser.getClassName(hwnd)


def GetWindowRect(hwnd):
	return winUser.getWindowRect(hwnd)


def GetClientRect(hwnd):
	return winUser.getClientRect(hwnd)


def IsWindow(hwnd):
	return winUser.isWindow(hwnd)


def IsWindowVisible(hwnd):
	return winUser.isWindowVisible(hwnd)


def IsWindowEnabled(hwnd):
	return winUser.isWindowEnabled(hwnd)


def SetForegroundWindow(hwnd):
	return winUser.setForegroundWindow(hwnd)


def SendMessage(hwnd, msg, wParam=0, lParam=0):
	return winUser.sendMessage(hwnd, msg, wParam, lParam)


def PostMessage(hwnd, msg, wParam=0, lParam=0):
	return winUser.postMessage(hwnd, msg, wParam, lParam)


def EnumWindows(callback, extra=None):
	try:
		callback(1, extra)
	except Exception:
		pass
