"""NVDA's winInputHook compatibility module.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

keyDownCallback = None
keyUpCallback = None
mouseCallback = None


def setCallbacks(keyDown=None, keyUp=None, mouse=None):
	global keyDownCallback, keyUpCallback, mouseCallback
	if keyDown is not None:
		keyDownCallback = keyDown
	if keyUp is not None:
		keyUpCallback = keyUp
	if mouse is not None:
		mouseCallback = mouse


def initialize():
	pass


def terminate():
	pass
