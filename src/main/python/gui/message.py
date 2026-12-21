# Nvidiator Android: gui.message - the message dialogs add-ons show to confirm things.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Covered by the GNU General Public License, version 2.

import wx


class MessageDialog(wx.Dialog):
	"""A message with Yes/No or OK/Cancel buttons. ShowModal returns the wx id the user chose."""

	def __init__(self, parent, message, caption="", style=wx.OK, **kwargs):
		super().__init__(parent, title=caption or "")
		self.message = message
		self._isAlert = True
		self._alertMessage = str(message)
		wx.StaticText(self, label=str(message))
		names = []
		if (style & wx.YES_NO) == wx.YES_NO:
			names = ["yes", "no"]
			if style & wx.CANCEL:
				names.append("cancel")
		else:
			if style & wx.OK:
				names.append("ok")
			if style & wx.APPLY:
				names.append("apply")
			if style & wx.CANCEL:
				names.append("cancel")
		if not names:
			names = ["ok"]
		self._stdButtons = names


from enum import Enum


class ReturnCode(Enum):
	"""NVDA's message dialog result codes, as gui.message.ReturnCode."""
	OK = 1
	CANCEL = 2
	YES = 3
	NO = 4
	APPLY = 5
	CLOSE = 6


class DialogType(Enum):
	"""NVDA's message dialog types."""
	STANDARD = "standard"
	WARNING = "warning"
	ERROR = "error"


class DefaultButtonSet:
	"""NVDA's default buttons for a message dialog: any of them may be None."""

	def __init__(self, ok=None, cancel=None, apply=None, close=None):
		self.ok = ok
		self.cancel = cancel
		self.apply = apply
		self.close = close

	def __iter__(self):
		return iter((self.ok, self.cancel, self.apply, self.close))


class DefaultButton(Enum):
	"""The buttons NVDA's new-style message dialog can add by name."""
	OK = ReturnCode.OK
	CANCEL = ReturnCode.CANCEL
	YES = ReturnCode.YES
	NO = ReturnCode.NO
	APPLY = ReturnCode.APPLY
	CLOSE = ReturnCode.CLOSE


def displayDialogAsModal(dialog):
	"""Shows a dialog and waits for the answer (NVDA's helper). Returns the dialog's result."""
	return dialog.ShowModal()


def isModalMessageBoxActive():
	"""NVDA's gui.message.isModalMessageBoxActive: False when no modal message box is open."""
	return False
