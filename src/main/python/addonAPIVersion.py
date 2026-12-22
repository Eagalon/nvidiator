# Nvidiator Android: NVDA's add-on API version, for real. Add-ons compare against this to
# gate features; the values follow NVDA's own API version history up to the version this
# port tracks. Part of Nvidiator Android, an unofficial port of NVDA to
# Android. Covered by the GNU General Public License, version 2.

import re
from typing import Tuple

#: NVDA's add-on API version as a tuple of three numbers (year, release, patch), as real NVDA has it.
CURRENT: Tuple[int, int, int] = (2025, 3, 0)  # matches buildVersion (NVDA 2025.3), as in NVDA
BACK_COMPAT_TO: Tuple[int, int, int] = (2025, 1, 0)

_versionPattern = re.compile(r"^(\d{1,4})\.(\d{1,2})(?:\.(\d{1,2}))?$")


def getAPIVersionTupleFromString(version: str):
	"""'2024.1' -> (2024, 1, 0). None when the text is not a version."""
	m = _versionPattern.match(str(version).strip())
	if not m:
		return None
	return (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0))


def formatForGUI(versionTuple) -> str:
	"""(2024, 1, 0) -> '2024.1'."""
	versionTuple = tuple(versionTuple)
	if len(versionTuple) > 2 and versionTuple[2] == 0:
		versionTuple = versionTuple[:2]
	return ".".join(str(x) for x in versionTuple)


class _VersionNumber(tuple):
	def __str__(self):
		return formatForGUI(self)


def getAPIVersion():
	"""(backCompatTo, current) as tuples, the way NVDA reports them."""
	return (BACK_COMPAT_TO, CURRENT)


def getAPIVersionText():
	return "%s (%s)" % (formatForGUI(CURRENT), formatForGUI(BACK_COMPAT_TO))


def isVersionSupported(testedVersion):
	"""True when an add-on asking for this API version can run here.

	Both ends count, as in NVDA's addonVersionCheck: the version may not be newer than
	CURRENT (the add-on expects features this build does not have) and may not be older than
	BACK_COMPAT_TO (this build has dropped the API the add-on was written against). A
	one-ended check blessed add-ons that the store's compatibility rule then refused, so the
	two now agree."""
	try:
		if isinstance(testedVersion, str):
			testedVersion = getAPIVersionTupleFromString(testedVersion)
		if testedVersion is None:
			return False
		v = tuple(testedVersion)
		v = v + (0,) * (3 - len(v))
		return BACK_COMPAT_TO <= v <= CURRENT
	except Exception:
		return False
