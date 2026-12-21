# Nvidiator Android: NVDA's gui.contextHelp for add-ons. On Android there is no F1 help
# window, so the mixin only keeps the names that add-on dialogs use. GPL v2.
import enum


class ContextHelpMixin:
	"""Dialogs list it first in their bases. Nothing to open on a phone."""

	helpId = ""

	def bindHelpEvent(self, helpId, window):
		return None

	def _onDialogActivateEvent(self, evt):
		return None


def writeRedirect(helpId, helpFilePath, contextHelpPath):
	return None


def showHelp(helpId: str, *args, **kwargs):
	return None


def bindHelpEvent(helpId: str, window):
	return None


class _ContextHelpEnum(enum.Enum):
	pass
