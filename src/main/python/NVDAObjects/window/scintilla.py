# Nvidiator Android: NVDA's Scintilla editor classes (Notepad++ and friends). Android has
# no Scintilla windows, so these exist so add-ons that import them can load; they are never
# created for a real object.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.

from textInfos.offsets import OffsetsTextInfo
from NVDAObjects import NVDAObject


class ScintillaTextInfo(OffsetsTextInfo):
	"""Text of a Scintilla editor."""


class Scintilla(NVDAObject):
	"""A Scintilla editor control."""
	TextInfo = ScintillaTextInfo
