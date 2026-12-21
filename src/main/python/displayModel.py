"""NVDA's displayModel compatibility module.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

import textInfos


class DisplayModelTextInfo(textInfos.TextInfo):
	pass


class EditableTextDisplayModelTextInfo(DisplayModelTextInfo):
	pass


def requestTextChangeNotificationsForWindow(hwnd, enable=True):
	pass
