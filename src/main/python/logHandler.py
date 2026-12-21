# Nvidiator Android: stand-in for NVDA's logHandler, sending NVDA's log calls to Android's log.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
import logging
import sys

_logger = logging.getLogger("nvda")
if not _logger.handlers:
	_h = logging.StreamHandler(sys.stderr)
	_h.setFormatter(logging.Formatter("NVDA %(levelname)s: %(message)s"))
	_logger.addHandler(_h)
	_logger.setLevel(logging.INFO)


class _RingHandler(logging.Handler):
	"""Keeps the newest log lines in memory for Tools > View log."""

	MAX = 3000

	def __init__(self):
		super().__init__()
		import collections
		import threading

		self.lines = collections.deque(maxlen=self.MAX)
		self.lock2 = threading.Lock()

	def emit(self, record):
		try:
			text = self.format(record)
		except Exception:
			return
		with self.lock2:
			self.lines.append(text)


_ring = None
for _x in _logger.handlers:
	if isinstance(_x, _RingHandler) or type(_x).__name__ == "_RingHandler":
		_ring = _x
if _ring is None:
	_ring = _RingHandler()
	import time as _time

	_fmt = logging.Formatter("%(levelname)s - %(module)s (%(asctime)s):\n%(message)s", "%H:%M:%S")
	_ring.setFormatter(_fmt)
	_logger.addHandler(_ring)


def getLogText():
	"""The NVDA log of this session, newest last (Tools > View log)."""
	with _ring.lock2:
		return "\n".join(_ring.lines)


class _Log:
	DEBUG = logging.DEBUG
	INFO = logging.INFO
	WARNING = logging.WARNING
	WARN = logging.WARNING
	ERROR = logging.ERROR
	CRITICAL = logging.CRITICAL
	IO = 12
	DEBUGWARNING = 15

	def io(self, msg, *a, **k):
		pass

	def critical(self, msg, *a, **k):
		_logger.critical(msg, *a, stacklevel=2, **{x: y for x, y in k.items() if x == "exc_info"})

	def setLevel(self, level):
		_logger.setLevel(level)

	def getEffectiveLevel(self):
		return _logger.getEffectiveLevel()

	def debug(self, msg, *a, **k):
		pass

	def debugWarning(self, msg, *a, **k):
		pass

	def info(self, msg, *a, **k):
		_logger.info(msg, *a, stacklevel=2, **{x: y for x, y in k.items() if x == "exc_info"})

	def warning(self, msg, *a, **k):
		_logger.warning(msg, *a, stacklevel=2, **{x: y for x, y in k.items() if x == "exc_info"})

	def error(self, msg, *a, **k):
		_logger.error(msg, *a, stacklevel=2, **{x: y for x, y in k.items() if x == "exc_info"})

	def exception(self, msg="", *a, **k):
		_logger.exception(self._safe(msg, a), stacklevel=2)

	def _safe(self, msg, a):
		"""Add-ons habitually log f-strings plus an argument (log.exception(f"...",
		exc)), which str % args can only answer with a TypeError. The message stays
		whole and the extra argument is printed after it instead."""
		try:
			if not a:
				return msg
			return str(msg) % a
		except (TypeError, ValueError):
			try:
				return " ".join([str(msg)] + [repr(x) for x in a])
			except Exception:
				return str(msg)

	def isEnabledFor(self, level):
		return _logger.isEnabledFor(level)


log = _Log()

Logger = _Log
