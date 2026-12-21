# Nvidiator Android: NVDA's background I/O thread. On Windows the thread sleeps inside
# SleepEx so APCs and overlapped completion routines can fire; on Android the same jobs
# are queued and run on this one background thread, which is what add-ons actually ask
# of it (queue the work, get it done off the main thread).
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.

import queue
import threading

from logHandler import log


class IoThread(threading.Thread):
	"""A thread used for background writes and raw I/O, e.g. for braille displays."""

	exit: bool = False

	def __init__(self, name=None):
		super().__init__(
			name=name or "%s.%s" % (self.__class__.__module__, self.__class__.__qualname__),
			daemon=True,
		)
		self._queue = queue.SimpleQueue()

	def run(self):
		try:
			while True:
				function = self._queue.get()
				if function is None:
					return
				try:
					function()
				except Exception:
					log.error("Error in queued function on IoThread", exc_info=True)
		except Exception:
			log.error("Exception in IoThread", exc_info=True)

	def queueCall(self, func, *args, **kwargs):
		"""Queues a Python function call on this thread."""
		self._queue.put(lambda: func(*args, **kwargs))

	def queueAsApc(self, func, param=0):
		"""Queues the function to run on this thread with one argument, the Windows APC
		shape. On a phone there are no APCs; the queue is the same service."""
		if not self.is_alive():
			raise RuntimeError("Thread is not running")
		self._queue.put(lambda: func(param))

	def queueAsCompletionRoutine(self, func, overlapped=None):
		"""Answers the callable Windows would have invoked when the overlapped operation
		finished; the call lands on func with (error, numberOfBytes, overlapped). Nothing
		completes by itself here - there is no device driving it - so the caller decides
		when."""
		if not self.is_alive():
			raise RuntimeError("Thread is not running")

		def _routine(error=0, numberOfBytes=0, _overlapped=None):
			try:
				func(error, numberOfBytes, _overlapped if _overlapped is not None else overlapped)
			except Exception:
				log.error("Error in completion routine on IoThread", exc_info=True)

		return _routine

	def setWaitableTimer(self, handle, dueTime, func, param=0):
		"""Runs func(param) once, dueTime milliseconds from now, on its own timer thread
		(the waitable-timer APC shape)."""
		if not self.is_alive():
			raise RuntimeError("Thread is not running")

		def _fire():
			try:
				func(param)
			except Exception:
				log.error("Error in waitable timer function on IoThread", exc_info=True)

		timer = threading.Timer(max(0, dueTime) / 1000.0, _fire)
		timer.daemon = True
		timer.start()
		return timer

	def stop(self, timeout=None):
		if not self.is_alive():
			raise RuntimeError("Thread is not running")
		self._queue.put(None)
		self.join(timeout)


#: The singletons the whole app shares. NVDA starts the I/O thread during core start-up
#: and opens a second one for device reads; on a phone there is no "later", so they
#: start as soon as they exist.
ioThread = IoThread()
ioThread.start()
bgThread = IoThread()
bgThread.start()
