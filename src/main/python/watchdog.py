# Nvidiator Android: real NVDA watchdog compatibility module.
# Covered by the GNU General Public License, version 2.
import contextlib
import threading

MIN_CORE_ALIVE_TIME = 0.5
RECOVER_ATTEMPT_INTERVAL = 0.05
RECOVER_ATTEMPT_MSG = 0
NORMAL_CORE_ALIVE_TIME = 10.0

isAttemptingRecovery = False
isRunning = True
_asleep = False


class CallCancelled(Exception):
	"""Raised when a watchdog-monitored call is cancelled."""
	pass


class WatchdogObserver:
	def __init__(self):
		self._alive = True

	def alive(self):
		self._alive = True


def alive():
	try:
		from nvidiator import androidApi
		svc = getattr(androidApi, "_service", None)
		if svc is not None and hasattr(svc, "pyBeat"):
			svc.pyBeat()
	except Exception:
		pass


@contextlib.contextmanager
def asleep():
	global _asleep
	prev = _asleep
	_asleep = True
	try:
		yield
	finally:
		_asleep = prev


def cancellableExecute(func, *args, **kwargs):
	return func(*args, **kwargs)


def cancellableSendMessage(hwnd, msg, wParam, lParam, flags=0, timeout=60000):
	try:
		import winUser
		return winUser.sendMessage(hwnd, msg, wParam, lParam)
	except Exception:
		return 0


def waitForFreezeRecovery():
	pass


def initialize():
	global isRunning
	isRunning = True


def terminate():
	global isRunning
	isRunning = False
