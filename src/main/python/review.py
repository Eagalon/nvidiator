"""NVDA's review mode compatibility module.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

modes = [
	("object", "Object review"),
	("document", "Document review"),
	("screen", "Screen review"),
]
_currentMode = 0


def getCurrentMode():
	return modes[_currentMode][0]


def setCurrentMode(mode, updateReviewPosition=True):
	global _currentMode
	for idx, (m, _) in enumerate(modes):
		if m == mode:
			_currentMode = idx
			return True
	return False


def nextMode(prev=False, startMode=None):
	global _currentMode
	_currentMode = (_currentMode + (-1 if prev else 1)) % len(modes)
	return modes[_currentMode][0]


def getPositionForCurrentMode(obj):
	return obj
