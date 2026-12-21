# Nvidiator Android: NVDAObjects.IAccessible.mozilla compatibility.
# Covered by the GNU General Public License, version 2.
from NVDAObjects.IAccessible import IAccessible


class Mozilla(IAccessible):
	pass


class Document(Mozilla):
	pass
