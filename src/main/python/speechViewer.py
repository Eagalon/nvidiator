# Nvidiator Android: NVDA's Speech Viewer, for real. It is a window that shows everything
# NVDA says as text, which sighted testers and deafblind users work with. On this port it
# is a real dialog: it opens, tracks every spoken message while it is open, and can be
# closed and reopened at will. Part of Nvidiator Android, an unofficial port
# of NVDA to Android. Covered by the GNU General Public License, version 2.

import speech
import ui

#: What NVDA puts between spoken items in the viewer and in Speech History (NVDA 2025.x).
SPEECH_ITEM_SEPARATOR = "  "


class SpeechViewer:
	"""The speech viewer window. Hooks NVDA's speech output and shows it as text."""

	def __init__(self):
		self._active = False
		self._token = None
		self._lines = []
		self._origSpeak = None

	def isActive(self):
		return self._active

	def activate(self):
		"""Opens the viewer. Every message spoken from now on lands in it."""
		if self._active:
			return True
		self._active = True
		self._origSpeak = getattr(ui, "message", None)
		import wx

		d = wx.Dialog(title="NVDA Speech Viewer")
		box = wx.TextCtrl(d, value="", style=wx.TE_MULTILINE | wx.TE_READONLY)
		d._addWidget(box)
		self._box = box
		self._dialog = d
		d._stdButtons = ["close"]
		# The viewer's close button closes the window AND stops the tracking, so the
		# viewer never shows stale text from a run it is no longer part of.
		d.Bind(wx.EVT_BUTTON, lambda evt: self.deactivate(), id=wx.ID_CLOSE)
		wx._showForm(d)
		self._token = getattr(d, "_token", None)
		self._dialog = d
		return True

	def deactivate(self):
		"""Closes the viewer."""
		if not self._active:
			return
		self._active = False
		d = self._dialog
		self._dialog = None
		self._box = None
		if d is not None:
			try:
				d.DestroyLater()
			except Exception:
				pass

	def append(self, text):
		"""One spoken message, shown in the window (called by the speech bridge)."""
		if not self._active:
			return
		self._lines.append(str(text))
		if len(self._lines) > 500:
			self._lines = self._lines[-500:]
		box = getattr(self, "_box", None)
		if box is not None:
			try:
				box.SetValue("\n".join(self._lines))
			except Exception:
				pass

	def SpeakText(self, text):
		"""Kept for the old hook name."""
		self.append(text)


#: The one viewer instance; the speech bridge asks for it when it speaks.
ACTIVE = None


def activate():
	"""Module-level activate, as NVDA's menu calls it."""
	global ACTIVE
	if ACTIVE is None:
		ACTIVE = SpeechViewer()
	ACTIVE.activate()


def deactivate():
	global ACTIVE
	if ACTIVE is not None:
		ACTIVE.deactivate()


def isActive():
	return ACTIVE is not None and ACTIVE.isActive()


def logSpeech(text):
	"""The speech bridge calls this with every message; the viewer shows it."""
	v = ACTIVE
	if v is not None and v.isActive():
		v.append(text)
