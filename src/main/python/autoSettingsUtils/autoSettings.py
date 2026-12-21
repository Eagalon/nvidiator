# Nvidiator Android: NVDA autoSettingsUtils.autoSettings.
# Covered by the GNU General Public License, version 2.
import baseObject


class AutoSettings(baseObject.AutoPropertyObject):
	supportedSettings = ()

	@classmethod
	def getId(cls):
		return getattr(cls, "name", cls.__name__)

	def initSettings(self):
		pass

	def loadSettings(self, onlyChanged=False):
		pass

	def saveSettings(self):
		pass
