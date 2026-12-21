# Nvidiator Android: NVDA 2024+ audio package.
# Covered by the GNU General Public License, version 2.
import enum


class SoundSplitState(enum.IntEnum):
	OFF = 0
	NVDA_BOTH_APPS_BOTH = 1
	NVDA_LEFT_APPS_RIGHT = 2
	NVDA_LEFT_APPS_BOTH = 3
	NVDA_RIGHT_APPS_LEFT = 4
	NVDA_RIGHT_APPS_BOTH = 5


_soundSplitState = SoundSplitState.OFF


def isSoundSplitSupported():
	return False


def getSoundSplitState():
	return _soundSplitState


def setSoundSplitState(state):
	global _soundSplitState
	_soundSplitState = SoundSplitState(int(state))
