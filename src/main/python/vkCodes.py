"""NVDA's vkCodes lookup module built from winUser.VK_* constants.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

import winUser

byName = {}
byCode = {}
for _name, _val in vars(winUser).items():
	if _name.startswith("VK_") and isinstance(_val, int):
		_short = _name[3:].lower()
		byName[_short] = (_val, False)
		byCode[(_val, False)] = _short
