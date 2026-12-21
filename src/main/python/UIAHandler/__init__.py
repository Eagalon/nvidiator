"""NVDA's UIAHandler compatibility package.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

UIA_ButtonControlTypeId = 50000
UIA_EditControlTypeId = 50004
UIA_ListControlTypeId = 50008
UIA_ListItemControlTypeId = 50007
UIA_TextControlTypeId = 50020
UIA_WindowControlTypeId = 50032
UIA_DocumentControlTypeId = 50030
UIA_HyperlinkControlTypeId = 50005
UIA_CheckBoxControlTypeId = 50002


class UIAHandler:
	isUIAAvailable = False
	clientObject = None

	def isUIAWindow(self, hwnd):
		return False


handler = UIAHandler()
