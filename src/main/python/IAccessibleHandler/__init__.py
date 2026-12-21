"""NVDA's IAccessibleHandler compatibility package.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

from winUser import CHILDID_SELF, OBJID_CLIENT  # noqa: F401

ROLE_SYSTEM_WINDOW = 9
ROLE_SYSTEM_CLIENT = 10
ROLE_SYSTEM_PUSHBUTTON = 43
ROLE_SYSTEM_TEXT = 42
STATE_SYSTEM_FOCUSED = 0x00000004
STATE_SYSTEM_SELECTED = 0x00000002
STATE_SYSTEM_CHECKED = 0x00000010
STATE_SYSTEM_INVISIBLE = 0x00008000


def accessibleObjectFromEvent(hwnd, objectID, childID):
	return None


def normalizeIAccessible(pacc):
	return pacc
