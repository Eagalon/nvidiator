# Nvidiator Android: NVDAObjects.IAccessible for add-ons that import it. Android has no IAccessible
# objects, so nothing is ever an instance of these classes.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
from NVDAObjects import Window


class IAccessible(Window):
	"""Stub of NVDA's MSAA object. Windows passes IAccessibleObject and IAccessibleChildID
	when building one; accept any keywords and keep them as attributes, since add-ons read
	them back (obj.IAccessibleObject)."""

	def __init__(self, *args, **kwargs):
		super().__init__()
		self.IAccessibleObject = kwargs.get("IAccessibleObject")
		self.IAccessibleChildID = kwargs.get("IAccessibleChildID", 0)
		for key, val in kwargs.items():
			if key not in ("IAccessibleObject", "IAccessibleChildID"):
				try:
					setattr(self, key, val)
				except Exception:
					pass


def getNVDAObjectFromEvent(hwnd, objID, childID):
	"""NVDA builds a Windows object from an event; Android has no such events, so there is
	never an object. Callers only handle None sensibly."""
	return None
