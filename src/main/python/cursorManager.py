# Nvidiator Android: NVDA's cursor manager, for real. A CursorManager gives any text the
# caret-style behaviour NVDA expects: moving by character, word, line, selection, and
# find. Add-ons mix it into their own text containers exactly like on Windows.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Covered by the GNU General Public License, version 2.

import api
import speech
import textInfos
import ui
from scriptHandler import script


class CursorManager:
	_CursorManager__gestures = {}

	"""Mixin over any object that can hand out textInfos (makeTextInfo)."""

	def _set_selection(self, info, reason=None):
		"""Moves the caret/selection to info (add-ons call this on a cursor manager)."""
		try:
			info.updateCaret()
		except Exception:
			pass

	def _getTextContainer(self):
		"""The object whose text this manager moves through."""
		return self

	def _makeTextInfo(self, position):
		return self._getTextContainer().makeTextInfo(position)

	# --- caret movement ---------------------------------------------------------------

	def _caretMovementScriptHelper(self, gesture, unit, direction=None):
		info = self._makeTextInfo(textInfos.POSITION_CARET)
		if direction is None:
			direction = -1 if getattr(gesture, "reverse", False) else 1
		try:
			info.expand(unit)
			info.move(unit, direction)
			info.updateCaret()
		except Exception:
			return
		self._speakAtCaret(info, unit)

	def _speakAtCaret(self, info, unit=None):
		try:
			if unit:
				info.expand(unit)
			else:
				info.expand(textInfos.UNIT_CHARACTER)
			speech.speakTextInfo(info, unit=unit or textInfos.UNIT_CHARACTER, reason=speech.REASON_CARET)
		except Exception:
			try:
				ui.message(info.text or "")
			except Exception:
				pass

	@script(description="Moves the caret by one character", gesture="fb:1")
	def script_moveCharacter(self, gesture):
		self._caretMovementScriptHelper(gesture, textInfos.UNIT_CHARACTER)

	@script(description="Moves the caret by one word", gesture="fb:2")
	def script_moveWord(self, gesture):
		self._caretMovementScriptHelper(gesture, textInfos.UNIT_WORD)

	@script(description="Moves the caret by one line", gesture="fb:3")
	def script_moveLine(self, gesture):
		self._caretMovementScriptHelper(gesture, textInfos.UNIT_LINE)

	@script(description="Moves the caret by one paragraph", gesture="fb:4")
	def script_moveParagraph(self, gesture):
		self._caretMovementScriptHelper(gesture, textInfos.UNIT_PARAGRAPH)

	# --- selection --------------------------------------------------------------------

	def _selectionMovementScriptHelper(self, gesture, unit, direction=1):
		info = self._makeTextInfo(textInfos.POSITION_SELECTION)
		try:
			info.move(unit, direction, to=True)
			info.updateSelection()
		except Exception:
			return
		try:
			speech.speakTextInfo(info, unit=unit, reason=speech.REASON_SELECTION)
		except Exception:
			pass

	@script(description="Selects forward one character", gesture="fb:5")
	def script_selectCharacter(self, gesture):
		self._selectionMovementScriptHelper(gesture, textInfos.UNIT_CHARACTER)

	@script(description="Selects forward one word", gesture="fb:6")
	def script_selectWord(self, gesture):
		self._selectionMovementScriptHelper(gesture, textInfos.UNIT_WORD)

	@script(description="Selects forward one line", gesture="fb:7")
	def script_selectLine(self, gesture):
		self._selectionMovementScriptHelper(gesture, textInfos.UNIT_LINE)

	def _get_selectionText(self):
		try:
			info = self._makeTextInfo(textInfos.POSITION_SELECTION)
			return info.text or ""
		except Exception:
			return ""

	def script_speakSelection(self, gesture):
		text = self._get_selectionText()
		if text:
			ui.message(text)
		else:
			ui.message("No selection")

	# --- find ---------------------------------------------------------------------------

	def _performFind(self, text, backwards=False):
		"""Searches from the caret for the text; speaks and selects when found."""
		if not text:
			return False
		info = self._makeTextInfo(textInfos.POSITION_CARET)
		try:
			found = info.find(str(text), backwards=backwards)
		except Exception:
			found = None
		if not found:
			ui.message("\"%s\" not found" % text)
			return False
		try:
			info.expand(textInfos.UNIT_LINE)
			info.updateCaret()
			info.updateSelection()
			speech.speakTextInfo(info, unit=textInfos.UNIT_LINE, reason=speech.REASON_CARET)
		except Exception:
			pass
		return True

	def find(self, text, backwards=False):
		return self._performFind(text, backwards)


# --- 2.7: names add-ons patch or subclass (Enhanced Find Dialog, Columns Review) ---------

_lastFindText = ""


def _scriptFind(self, gesture):
	"""Asks for text with a simple dialog, then searches from the caret."""
	global _lastFindText
	try:
		import wx

		dlg = FindDialog(None, self, _lastFindText, False, False)
		if dlg.ShowModal() == wx.ID_OK:
			_lastFindText = dlg.findTextField.GetValue()
			self._performFind(_lastFindText)
	except Exception:
		ui.message("The find window could not open.")


def _scriptFindNext(self, gesture):
	if _lastFindText:
		self._performFind(_lastFindText)
	else:
		_scriptFind(self, gesture)


def _scriptFindPrevious(self, gesture):
	if _lastFindText:
		self._performFind(_lastFindText, backwards=True)
	else:
		_scriptFind(self, gesture)


_scriptFind.__doc__ = "find a text string from the current cursor position"
_scriptFindNext.__doc__ = "find the next occurrence of the previously entered text string from the current cursor's position"
_scriptFindPrevious.__doc__ = "find the previous occurrence of the previously entered text string from the current cursor's position"
CursorManager.script_find = script(description=_scriptFind.__doc__, gesture="kb:NVDA+control+f")(_scriptFind)
CursorManager.script_findNext = script(description=_scriptFindNext.__doc__, gesture="kb:NVDA+f3")(_scriptFindNext)
CursorManager.script_findPrevious = script(description=_scriptFindPrevious.__doc__, gesture="kb:NVDA+shift+f3")(_scriptFindPrevious)


def _makeFindDialog():
	import wx

	class FindDialog(wx.Dialog):
		"""NVDA's find dialog: text, case sensitive, OK and Cancel."""

		def __init__(self, parent, cursorManager, text="", caseSensitive=False, searchEntireDocument=False):
			super().__init__(parent, title="Find")
			self.activeCursorManager = cursorManager
			sizer = wx.BoxSizer(wx.VERTICAL)
			box = wx.BoxSizer(wx.VERTICAL)
			box.Add(wx.StaticText(self, label="Type the text you want to find"))
			self.findTextField = wx.TextCtrl(self, value=text or "")
			box.Add(self.findTextField)
			self.caseSensitiveCheckBox = wx.CheckBox(self, label="Case sensitive")
			self.caseSensitiveCheckBox.SetValue(bool(caseSensitive))
			box.Add(self.caseSensitiveCheckBox)
			sizer.Add(box)
			sizer.Add(self.CreateButtonSizer(wx.OK | wx.CANCEL))
			self.SetSizer(sizer)
			self.Bind(wx.EVT_BUTTON, self.onOk, id=wx.ID_OK)

		def onOk(self, evt):
			self.EndModal(wx.ID_OK)

	return FindDialog


def __getattr__(name):
	if name == "FindDialog":
		cls = _makeFindDialog()
		globals()["FindDialog"] = cls
		return cls
	raise AttributeError(name)
