# Nvidiator Android: NVDA utils.displayString compatibility.
# Covered by the GNU General Public License, version 2.
#
# NVDA's own enum classes carry their translated wording in a `_displayStringLabels` mapping
# (controlTypes.role._roleLabels, controlTypes.state._stateLabels, the format field tables) and
# read it back through `displayString`. An earlier version of this file returned the member's
# own name instead, so roles and states were spoken as "checkbox" and "editabletext" in every
# language: 156 role labels and 51 state labels were built at import and never used.
import enum


class _DisplayStringMixin:
	"""NVDA's translated label for a member, falling back to the member's own name.

	Deliberately not an ABC. NVDA's version uses `abstractproperty`, which forces a second
	metaclass (`_DisplayStringEnumMixinMeta`) so that mixin, str and Enum can be combined, and
	that metaclass is what breaks add-on classes which mix in their own. A plain property keeps
	the same contract with one metaclass fewer.
	"""

	@property
	def _displayStringLabels(self) -> dict:
		"""The translated labels for this enum. Overridden by every NVDA class that has them."""
		return {}

	@property
	def displayString(self) -> str:
		labels = getattr(self, "_displayStringLabels", None)
		# `in`, not `.get`: a label may legitimately be the empty string (IsCurrent.NO), and
		# that must not fall through to the member name.
		if labels and self in labels:
			return labels[self]
		# A member NVDA has not given a label still has to say something, so the name is the
		# fallback rather than the KeyError NVDA raises.
		return self.name.replace("_", " ").lower()


class DisplayStringIntEnum(_DisplayStringMixin, enum.IntEnum):
	"""An IntEnum whose displayString is its translated label."""


class DisplayStringStrEnum(_DisplayStringMixin, str, enum.Enum):
	"""A str Enum whose displayString is its translated label."""
