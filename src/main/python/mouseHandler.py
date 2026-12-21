"""NVDA's mouseHandler module.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

curMousePos = (0, 0)
currentMouseShape = "arrow"


def getMousePos():
	return curMousePos


def executeMouseMoveEvent(x, y):
	global curMousePos
	curMousePos = (int(x), int(y))


def executeMouseEvent(flags, x, y, data=0):
	executeMouseMoveEvent(x, y)


def setMouseShape(shape):
	global currentMouseShape
	currentMouseShape = str(shape or "arrow")
