# Nvidiator Android: NVDA's say-all (read everything from here down). On Android the read-everything
# gesture is handled by the app itself; add-ons get a real module so their imports and their
# checks ("am I interrupting say-all?") work.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.

import threading
from enum import Enum


class CURSOR(Enum):
	"""Which cursor a say-all runs from, as NVDA's sayAll.CURSOR. Add-ons pass one
	when they resume say-all from a bookmark or a specific position."""

	CARET = 1
	# NVDA's clipboard-mode say-all is a desktop screen-reader feature; on a phone
	# there is no clipboard buffer to read from, so only the caret cursor exists.
	CLIPBOARD = 2


_lock = threading.Lock()
_active = None


class SayAllHandler:
	"""Whether say-all is running, as NVDA's SayAllHandler."""

	@classmethod
	def isRunning(cls):
		with _lock:
			return _active is not None

	@classmethod
	def stop(cls):
		"""Stops say-all. Nothing to stop on Android unless an add-on started one."""
		with _lock:
			global _active
			active = _active
			_active = None
		if active is not None:
			try:
				active()
			except Exception:
				pass

	@classmethod
	def start(cls, stopCallback=None):
		"""Marks say-all running; stopCallback is called when stop() is used."""
		with _lock:
			global _active
			_active = stopCallback


#: NVDA exposes the handler as SayAllHandler and, historically, sayAll.SayAll
SayAll = SayAllHandler


def stop():
	SayAllHandler.stop()


def isRunning():
	return SayAllHandler.isRunning()


class _SpeakWithoutPauses:
	"""NVDA's speech-without-pauses helper. It speaks through the speech pipeline, which
	add-ons may replace (phonetic punctuation patches this attribute)."""

	speak = None

	def __init__(self):
		import speech.speech as _s

		self.speak = _s.speak


SayAllHandler.speechWithoutPausesInstance = _SpeakWithoutPauses()
