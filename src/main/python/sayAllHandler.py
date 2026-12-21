"""NVDA's sayAllHandler compatibility module.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

from speech import sayAll  # noqa: F401

CURSOR_CARET = 0
CURSOR_REVIEW = 1
lastSayAllMode = CURSOR_CARET


def isRunning():
	return False


def readText(cursor=CURSOR_CARET):
	pass


def stop():
	pass
