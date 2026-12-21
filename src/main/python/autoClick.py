# Nvidiator Android: autoClick - the auto-clicking helper for add-ons. It looks at what is on
# screen through the accessibility service and clicks a button whose text matches, so an add-on
# can, for example, skip a YouTube ad the moment a Skip button appears. Nothing is clicked when
# no matching button is visible.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Covered by the GNU General Public License, version 2.

import json

from nvidiator import androidApi


def _service():
	return androidApi._service


def findAndClick(texts, package=None) -> bool:
	"""Clicks the first visible, clickable control whose text (or description) equals one of
	L{texts}, ignoring case. When L{package} is given, only controls of that app are considered.
	Returns True when something was clicked."""
	svc = _service()
	if svc is None:
		return False
	if isinstance(texts, str):
		texts = [texts]
	wanted = [str(t).strip().casefold() for t in texts if str(t).strip()]
	if not wanted:
		return False
	try:
		return bool(svc.pyFindAndClick(json.dumps(wanted), package or ""))
	except Exception:
		return False


#: Same thing under the name add-ons expect for "skip if the button is there".
clickIfVisible = findAndClick


def available() -> bool:
	"""True when the screen reader is running and can click things."""
	return _service() is not None
