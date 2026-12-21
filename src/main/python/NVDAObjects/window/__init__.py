# Nvidiator Android: NVDAObjects.window for add-ons that import it (see NVDAObjects/__init__.py).
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
from NVDAObjects import Window  # noqa: F401
from NVDAObjects import NVDAObject  # noqa: F401


class winword(Window):
	"""Stub of NVDA's Microsoft Word objects (NVDAObjects.window.winword). No Word document
	ever appears on Android, so nothing is an instance of these classes and isinstance
	checks such as ``isinstance(focus, winword.WordDocument)`` are simply False."""

	class WordDocument(Window):
		pass

	class WordCollection(Window):
		pass
