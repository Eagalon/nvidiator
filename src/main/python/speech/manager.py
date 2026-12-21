"""NVDA's speech.manager compatibility module with pre_synthSpeak extension point.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

from extensionPoints import Action

pre_synthSpeak = Action()


class SpeechManager:
	def __init__(self):
		self._queue = []
		self.pre_synthSpeak = pre_synthSpeak

	def cancel(self):
		self._queue.clear()


_manager = SpeechManager()
