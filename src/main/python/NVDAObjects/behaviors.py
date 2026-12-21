# Nvidiator Android: NVDAObjects.behaviors. NVDA's mixin classes that add-ons import to give
# their own objects the usual behaviour: dialog text, edit fields, progress bars, live text,
# terminals, rows, tool tips and notifications. These are simple but working versions that
# speak through the Android service. They are mixed into NVDAObject subclasses the same way
# as in NVDA (clsList.insert(0, SomeBehavior)).
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
import threading
import time

import controlTypes
import textInfos

from . import NVDAObject
from editableText import EditableText as _EditableTextMixin


def _kids(obj):
	"""The child objects of an object: its own list, else the Android node's children."""
	try:
		c = obj.children
		if c:
			return list(c)
	except Exception:
		pass
	out = []
	node = getattr(obj, "_node", None)
	if node is None:
		return out
	try:
		for i in range(int(node.getChildCount())):
			c = node.getChild(i)
			if c is not None:
				out.append(c)
	except Exception:
		pass
	return out


def _text(x):
	"""The spoken text of a child, whether it is an NVDAObject or an Android node."""
	try:
		n = getattr(x, "name", None)
		if isinstance(n, str) and n:
			return n
	except Exception:
		pass
	try:
		t = x.getText()
		if t:
			return str(t)
	except Exception:
		pass
	try:
		t = x.getContentDescription()
		if t:
			return str(t)
	except Exception:
		pass
	return ""


def _say(text):
	if not text:
		return
	import ui

	ui.message(text)


class Dialog(NVDAObject):
	"""A dialog: when it opens, its static text (not its buttons and fields) is its description."""

	#: Roles of the children that are only text.
	STATIC_ROLES = (getattr(controlTypes.Role, "STATICTEXT", None), getattr(controlTypes.Role, "LABEL", None))

	def _get_description(self):
		given = self.__dict__.get("_descriptionOverride")
		if given:
			return given
		return self.getDialogText(self)

	def _set_description(self, value):
		self.__dict__["_descriptionOverride"] = value

	def getDialogText(self, obj, allowFocusedDescendants=True, _recurseLevel=0):
		parts = []
		if _recurseLevel > 4:
			return ""
		for c in _kids(obj):
			node = c if not isinstance(c, NVDAObject) else getattr(c, "_node", None)
			focusable = False
			try:
				focusable = bool(c.isFocusable) if isinstance(c, NVDAObject) else bool(node.isFocusable())
			except Exception:
				pass
			if focusable and not isinstance(c, NVDAObject) and not allowFocusedDescendants:
				continue
			t = ""
			if not focusable:
				t = _text(c)
			if t:
				parts.append(t)
			else:
				sub = self.getDialogText(c, allowFocusedDescendants, _recurseLevel + 1)
				if sub:
					parts.append(sub)
		return " ".join(parts)

	def event_focusEntered(self):
		self.event_gainFocus()

	def event_gainFocus(self):
		pass


class EditableText(_EditableTextMixin, NVDAObject):
	"""An edit field that reports its caret, typed characters and selection."""

	#: When True, a changed selection is announced after caret moves.
	shouldFireCaretMovementFailedEvents = False
	announceNewLineText = True
	caretMovementFailed = False

	def detectPossibleSelectionChange(self):
		"""Add-ons wrap this to follow selection changes. The reader checks the selection after caret moves."""
		try:
			self.event_caret()
		except Exception:
			pass

	def event_caret(self):
		try:
			info = self.makeTextInfo(textInfos.POSITION_CARET)
			self._lastCaretInfo = info
		except Exception:
			pass

	def event_typedCharacter(self, ch):
		try:
			self._typingScriptHelper(ch)
		except Exception:
			pass

	def initOverlayClass(self):
		pass


class EditableTextWithoutAutoSelectDetection(EditableText):
	"""For edit fields that do not report selection changes by themselves: the reader
	checks the selection after each caret move."""

	def event_gainFocus(self):
		try:
			self._lastSelectionState = self._selectionState()
		except Exception:
			self._lastSelectionState = None

	def _selectionState(self):
		info = self.makeTextInfo(textInfos.POSITION_SELECTION)
		return (getattr(info, "_startOffset", None), getattr(info, "_endOffset", None))

	def detectPossibleSelectionChange(self):
		try:
			now = self._selectionState()
		except Exception:
			return False
		changed = now != getattr(self, "_lastSelectionState", None)
		self._lastSelectionState = now
		if changed:
			try:
				self._announceSelectionChange()
			except Exception:
				pass
		return changed


class EditableTextWithAutoSelectDetection(EditableText):
	"""For edit fields that report selection changes themselves."""

	def event_textSelectionChange(self):
		try:
			self._announceSelectionChange()
		except Exception:
			pass


class EditableTextWithSuggestions(NVDAObject):
	"""An edit field with a list of suggestions (a search box). A suggestion list that opens is
	announced as a count, and one that closes is announced as closed."""

	announceSuggestions = True
	_suggestionsOpen = False

	def event_suggestionsOpened(self, count=None):
		self._suggestionsOpen = True
		if self.announceSuggestions:
			_say("Suggestions available" if count is None else "%s suggestions" % count)

	def event_suggestionsClosed(self):
		if self._suggestionsOpen and self.announceSuggestions:
			_say("Suggestions closed")
		self._suggestionsOpen = False


class ProgressBar(NVDAObject):
	"""A progress bar. A change of value beeps (higher pitch for more progress) and the value
	can be spoken, as the reader's progress bar setting says."""

	BASE_BEEP_FREQ = 110
	progressValueCache = {}

	def _get_progressValue(self):
		try:
			return float(str(self.value).strip().rstrip("%").replace(",", "."))
		except Exception:
			return None

	def event_valueChange(self):
		v = self.progressValue
		key = id(self)
		if v is None or self.progressValueCache.get(key) == v:
			return
		self.progressValueCache[key] = v
		try:
			import tones

			tones.beep(self.BASE_BEEP_FREQ * 2 ** (v / 25.0), 40)
		except Exception:
			pass


class LiveText(NVDAObject):
	"""An object whose text changes by itself (a console). Watches its text and speaks the
	new lines."""

	#: Seconds between two checks.
	pollInterval = 0.5
	#: Text from the earlier check.
	_oldText = None
	_monitoring = False
	_monitorThread = None

	def _getText(self):
		try:
			return self.makeTextInfo(textInfos.POSITION_ALL).text
		except Exception:
			return str(self.name or "")

	def _calculateNewText(self, newText, oldText):
		import diffHandler

		return diffHandler.getAddedLines(oldText, newText)

	def _reportNewText(self, line):
		_say(line)

	def _reportNewLines(self, lines):
		for line in lines:
			self._reportNewText(line)

	def _checkForNewText(self):
		newText = self._getText()
		old = self._oldText
		self._oldText = newText
		if old is None or old == newText:
			return
		lines = self._calculateNewText(newText, old)
		if isinstance(lines, str):
			lines = lines.splitlines()
		self._reportNewLines([x for x in (lines or []) if str(x).strip()])

	def _monitor(self):
		while self._monitoring:
			try:
				self._checkForNewText()
			except Exception:
				pass
			time.sleep(self.pollInterval)

	def startMonitoring(self):
		if self._monitoring:
			return
		self._monitoring = True
		try:
			self._oldText = self._getText()
		except Exception:
			self._oldText = None
		self._monitorThread = threading.Thread(target=self._monitor, name="LiveText", daemon=True)
		self._monitorThread.start()

	def stopMonitoring(self):
		self._monitoring = False

	def event_textChange(self):
		if not self._monitoring:
			try:
				self._checkForNewText()
			except Exception:
				pass

	event_gainFocus = lambda self: self.startMonitoring()
	event_loseFocus = lambda self: self.stopMonitoring()


class Terminal(LiveText, _EditableTextMixin):
	"""A terminal: live text, plus typed characters spoken from the screen output."""

	TextInfo = None
	suppressMonitorBriefly = False

	def event_typedCharacter(self, ch):
		# The echo in the output is read as new text; the typed character itself is not repeated.
		pass


class _FakeCellMixin:
	def _get_cells(self):
		return _kids(self)


class RowWithoutCellObjects(NVDAObject):
	"""A table row that has no cell objects: its cells are read as one line of text."""

	def _get_name(self):
		given = self.__dict__.get("_nameOverride")
		if given:
			return given
		return ", ".join(t for t in (_text(c) for c in _kids(self)) if t)

	def _set_name(self, value):
		self.__dict__["_nameOverride"] = value


class RowWithFakeNavigation(NVDAObject):
	"""A table row where table keys (control+alt+arrows) move over its cells as if they were
	real cells. The current cell index is kept here."""

	_savedColumnNumber = None

	def _cells(self):
		return _kids(self)

	def script_moveToNextColumn(self, gesture=None):
		self._moveColumn(1)

	def script_moveToPreviousColumn(self, gesture=None):
		self._moveColumn(-1)

	def _moveColumn(self, step):
		cells = self._cells()
		cur = self._savedColumnNumber if self._savedColumnNumber is not None else (-1 if step > 0 else len(cells))
		new = cur + step
		if not 0 <= new < len(cells):
			_say("No more columns")
			return
		self._savedColumnNumber = new
		_say(_text(cells[new]))


class FocusableUnfocusableContainer(NVDAObject):
	"""A container that is focusable but whose focus should go to its first focusable child."""

	isFocusable = True

	def _get_shouldAllowIAccessibleFocusEvent(self):
		return False

	def event_gainFocus(self):
		for c in _kids(self):
			try:
				if (c.isFocusable if isinstance(c, NVDAObject) else c.isFocusable()):
					if isinstance(c, NVDAObject):
						c.setFocus()
					else:
						c.performAction(64)   # ACTION_ACCESSIBILITY_FOCUS
					return
			except Exception:
				continue


class ToolTip(NVDAObject):
	"""A tool tip: its text is spoken when it appears, if the reader speaks tool tips."""

	event_toolTip = None

	def event_show(self):
		try:
			import config

			if not config.conf["presentation"]["reportTooltips"]:
				return
		except Exception:
			pass
		_say(str(self.name or ""))


class Notification(NVDAObject):
	"""A notification (toast): it is spoken when it appears, if the reader speaks notifications."""

	def event_alert(self):
		try:
			import config

			if not config.conf["presentation"]["reportHelpBalloons"]:
				return
		except Exception:
			pass
		text = " ".join(t for t in (str(self.name or ""), str(self.description or "")) if t)
		_say(text)


class CandidateItem(NVDAObject):
	"""An item in an input method's candidate list: spoken with its number and its text."""

	def getFormattedCandidateName(self, number, candidate):
		return "%s %s" % (number, candidate)

	def getFormattedCandidateDescription(self, candidate):
		return ""

	def reportFocus(self):
		_say(str(self.name or ""))

	def event_gainFocus(self):
		self.reportFocus()


class ComboBox(NVDAObject):
	"""A combo box: the value is the selected text, spoken on change."""

	def event_valueChange(self):
		_say(str(self.value or ""))


class InputFieldWithSuggestions(EditableTextWithSuggestions):
	pass


class RowWithFakeNavigationAndTable(RowWithFakeNavigation):
	pass


class WebDialog(Dialog):
	"""A dialog inside a web page: like Dialog."""


class EnhancedEditableTextWithoutAutoSelectDetection(EditableTextWithoutAutoSelectDetection):
	pass


class EditableTextBase(EditableText):
	pass


class GenericWinEventLiveText(LiveText):
	pass


class _FakeTableCell(NVDAObject):
	"""A cell made from a row's child, for rows without real cell objects."""

	def __init__(self, parent=None, column=1, **kw):
		super().__init__(parent=parent, **kw)
		self.columnNumber = column


class FakeEmbeddingTextInfo(textInfos.TextInfo):
	pass
