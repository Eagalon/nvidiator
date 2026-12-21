# Nvidiator Android: NVDA autoSettingsUtils.utils.
# Covered by the GNU General Public License, version 2.
class StringParameterInfo:
	def __init__(self, id: str, displayName: str):
		self.id = id
		self.displayName = displayName

	def __repr__(self):
		return f"StringParameterInfo(id={self.id!r}, displayName={self.displayName!r})"


class UnsupportedConfigParameterError(NotImplementedError):
	pass
