# Nvidiator Android: NVDA utils.displayString compatibility.
# Covered by the GNU General Public License, version 2.
import enum


class DisplayStringIntEnum(enum.IntEnum):
	@property
	def displayString(self):
		return self.name.replace("_", " ").lower()


class DisplayStringStrEnum(str, enum.Enum):
	@property
	def displayString(self):
		return self.name.replace("_", " ").lower()
