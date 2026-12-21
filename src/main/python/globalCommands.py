"""NVDA's globalCommands module with official script category constants and GlobalCommands.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

import baseObject
import ui
import api

SCRCAT_SPEECH = "Speech"
SCRCAT_BRAILLE = "Braille"
SCRCAT_CONFIG = "Configuration"
SCRCAT_FOCUS = "System focus"
SCRCAT_SYSTEM = "System status"
SCRCAT_TEXTREVIEW = "Text review"
SCRCAT_OBJECTNAVIGATION = "Object navigation"
SCRCAT_TOOLS = "Tools"
SCRCAT_BROWSEMODE = "Browse mode"
SCRCAT_DOCUMENTFORMATTING = "Document formatting"
SCRCAT_INPUT = "Input"
SCRCAT_MOUSE = "Mouse"
SCRCAT_SYSTEMCARET = "System caret"
SCRCAT_TOUCH = "Touch screen"
SCRCAT_VISION = "Vision"
SCRCAT_MISC = "Miscellaneous"


class GlobalCommands(baseObject.ScriptableObject):
	"""Container for global NVDA commands so add-ons (e.g. Clock) can inspect or override them."""

	def script_dateTime(self, gesture):
		"""Reports the current time or date."""
		import datetime
		ui.message(datetime.datetime.now().strftime("%X"))

	def script_sayBatteryStatus(self, gesture):
		"""Reports battery level and power status."""
		import power
		ui.message(str(power.reportBatteryStatus() or ""))

	def script_reportClipboardText(self, gesture):
		"""Reports text on the clipboard."""
		text = api.getClipData()
		ui.message(text if text else "There is no text on the clipboard")

	def script_reportCurrentFocus(self, gesture):
		"""Reports the current focus object."""
		obj = api.getFocusObject()
		if obj is not None:
			ui.message(getattr(obj, "name", "") or "")

	def script_title(self, gesture):
		"""Reports the foreground window title."""
		fg = api.getForegroundObject()
		if fg is not None:
			ui.message(getattr(fg, "name", "") or "")

	def script_sayAll(self, gesture):
		"""Reads from the current position."""
		pass

	def script_speechMode(self, gesture):
		"""Cycles speech modes."""
		pass

	def script_toggleInputHelp(self, gesture):
		"""Toggles input help."""
		pass

	def script_quit(self, gesture):
		"""Exits NVDA."""
		pass

	def __getattr__(self, name):
		if name.startswith("script_"):
			def _stub(self, gesture=None):
				pass
			_stub.__name__ = name
			setattr(GlobalCommands, name, _stub)
			return getattr(self, name)
		raise AttributeError(name)


commands = GlobalCommands()
