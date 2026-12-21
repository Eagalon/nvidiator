# Nvidiator Android: real audioDucking module wired to Android audioDucking preference.
# Covered by the GNU General Public License, version 2.
import enum


class AudioDuckingMode(enum.IntEnum):
	NONE = 0
	OUTPUTTING = 1
	ALWAYS = 2


_mode = AudioDuckingMode.OUTPUTTING


def isAudioDuckingSupported():
	return True


def getAudioDuckingMode():
	try:
		from nvidiator import androidApi
		v = androidApi.getPref("audioDucking")
		if str(v).lower() == "false":
			return AudioDuckingMode.NONE
	except Exception:
		pass
	return _mode


def setAudioDuckingMode(mode):
	global _mode
	_mode = AudioDuckingMode(int(mode))
	try:
		from nvidiator import androidApi
		androidApi.setPref("audioDucking", "true" if _mode != AudioDuckingMode.NONE else "false")
	except Exception:
		pass


class AudioDucker:
	def __init__(self):
		self._enabled = False

	def enable(self):
		self._enabled = True

	def disable(self):
		self._enabled = False
