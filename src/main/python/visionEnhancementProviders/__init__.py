# Nvidiator Android: NVDA visionEnhancementProviders package.
# Covered by the GNU General Public License, version 2.
import baseObject


class VisionEnhancementProvider(baseObject.AutoPropertyObject):
	name = ""
	description = ""

	@classmethod
	def check(cls):
		return False
