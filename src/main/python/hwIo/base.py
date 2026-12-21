# Nvidiator Android: the base class for raw device I/O. On Windows it watches a device
# handle with overlapped reads; a phone has no such handles, so the class keeps the
# shape add-ons build on (construct, write, close, wait) and every device answer is
# honest about the missing hardware.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.

import ctypes
import weakref

from logHandler import log


def _isDebug() -> bool:
	"""The I/O debug flag lives in NVDA's config; on a phone the flag exists and reads
	False unless the user turned the debug log on."""
	try:
		import config

		return bool(config.conf["debugLog"]["hwIo"])
	except Exception:
		return False


class IoBase:
	"""Base class for raw I/O. This watches for data of a specified size and calls a
	callback when it is received."""

	def __init__(
		self,
		fileHandle,
		onReceive,
		writeFileHandle=None,
		onReceiveSize: int = 1,
		onReadError=None,
		ioThread=None,
	):
		self._file = fileHandle
		self._onReceive = onReceive
		self._writeFile = writeFileHandle if writeFileHandle is not None else fileHandle
		self._readSize = onReceiveSize
		self._onReadError = onReadError
		self._readBuf = ctypes.create_string_buffer(max(1, onReceiveSize))
		self._closed = False
		if ioThread is None:
			from . import bgThread as ioThread
		self._ioThreadRef = weakref.ref(ioThread)

	def write(self, data: bytes):
		if not isinstance(data, bytes):
			raise TypeError("Expected argument 'data' to be of type 'bytes'")
		raise OSError("Device I/O is not available on Android")

	def waitForRead(self, timeout: float) -> bool:
		"""Nothing ever arrives - there is no device behind the handle - so the wait
		always answers False, the Windows WAIT_TIMEOUT shape."""
		return False

	def close(self):
		if getattr(self, "_closed", False):
			return
		self._closed = True
		self._onReceive = None
		self._onReadError = None

	def __del__(self):
		try:
			self.close()
		except AttributeError:
			pass

	def _asyncRead(self, param=None):
		"""No device, no read; queued here so a driver's start-up sequence completes."""
		return None

	def _ioDone(self, error, numberOfBytes, _overlapped=None):
		if self._closed:
			return
		if numberOfBytes == 0 and self._onReadError is None:
			return
		if self._onReceive is not None:
			self._onReceive(self._readBuf.raw[:numberOfBytes])
