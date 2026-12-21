# Nvidiator Android: the screen snapshot module OCR add-ons read. captureScreen saves what
# is on the screen as a PNG and hands back its path; screenText returns everything on the
# screen as text, the way the screen reader sees it.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.

from nvidiator import androidApi


def captureScreen(**kwargs):
	"""A PNG of the whole screen, as a path. Returns "" when the phone cannot take
	screenshots from a background service (Android 10 and older)."""
	return str(_svc().pyTakeScreenshot() or "")


def screenText():
	"""Everything visible on the screen as one text, gathered from the real items."""
	return str(_svc().pyScreenText() or "")


def _svc():
	return androidApi._svc()


def capture(*args, **kwargs):
	return captureScreen(*args, **kwargs)
