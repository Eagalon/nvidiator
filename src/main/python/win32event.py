"""Real pywin32 win32event compatibility layer backed by threading.Event.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

import threading

INFINITE = 0xFFFFFFFF
WAIT_OBJECT_0 = 0
WAIT_TIMEOUT = 258
WAIT_FAILED = 0xFFFFFFFF


class _WinEvent:
	def __init__(self, manual=False, initial=False):
		self._manual = bool(manual)
		self._ev = threading.Event()
		if initial:
			self._ev.set()

	def set(self):
		self._ev.set()

	def reset(self):
		self._ev.clear()

	def wait(self, ms):
		timeout = None if ms == INFINITE or ms < 0 else (ms / 1000.0)
		ok = self._ev.wait(timeout)
		if ok and not self._manual:
			self._ev.clear()
		return WAIT_OBJECT_0 if ok else WAIT_TIMEOUT


def CreateEvent(sa=None, manualReset=False, initialState=False, name=None):
	return _WinEvent(manualReset, initialState)


def SetEvent(handle):
	if isinstance(handle, _WinEvent):
		handle.set()


def ResetEvent(handle):
	if isinstance(handle, _WinEvent):
		handle.reset()


def WaitForSingleObject(handle, ms):
	if isinstance(handle, _WinEvent):
		return handle.wait(ms)
	return WAIT_OBJECT_0
