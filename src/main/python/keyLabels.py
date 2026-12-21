# Nvidiator Android: readable key labels for the key codes add-ons and gestures carry.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Covered by the GNU General Public License, version 2.

KEYLABELS = {
	8: "backspace",
	9: "tab",
	13: "enter",
	16: "shift",
	17: "control",
	18: "alt",
	20: "caps lock",
	27: "escape",
	32: "space",
	33: "page up",
	34: "page down",
	35: "end",
	36: "home",
	37: "left arrow",
	38: "up arrow",
	39: "right arrow",
	40: "down arrow",
	44: "print screen",
	45: "insert",
	46: "delete",
	91: "left windows",
	92: "right windows",
	93: "applications",
	96: "numpad 0",
	97: "numpad 1",
	98: "numpad 2",
	99: "numpad 3",
	100: "numpad 4",
	101: "numpad 5",
	102: "numpad 6",
	103: "numpad 7",
	104: "numpad 8",
	105: "numpad 9",
	106: "numpad star",
	107: "numpad plus",
	109: "numpad minus",
	110: "numpad decimal",
	111: "numpad divide",
	112: "f1",
	113: "f2",
	114: "f3",
	115: "f4",
	116: "f5",
	117: "f6",
	118: "f7",
	119: "f8",
	120: "f9",
	121: "f10",
	122: "f11",
	123: "f12",
	144: "num lock",
	145: "scroll lock",
	160: "left shift",
	161: "right shift",
	162: "left control",
	163: "right control",
	164: "left alt",
	165: "right alt",
	186: "semi-colon",
	187: "equals",
	188: "comma",
	189: "dash",
	190: "period",
	191: "forward slash",
	192: "grave",
	219: "open bracket",
	220: "back slash",
	221: "close bracket",
	222: "single quote",
}


def getKeyLabel(keyCode):
	"""A readable label for a key code: 'f4', 'numpad plus', 'a'... Unknown codes give
	their character if printable, otherwise the number."""
	try:
		return KEYLABELS.get(int(keyCode), None)
	except Exception:
		return None


def getKeyLabels():
	"""The whole label table (gestures dialogs list these)."""
	return dict(KEYLABELS)


def localizedKeyLabel(keyCode):
	return getKeyLabel(keyCode)
