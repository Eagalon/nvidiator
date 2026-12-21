# Nvidiator Android: NVDA's editable text helper, for real. EditableText drives a text
# control through its caret: typing announcements, selection changes, word/character
# movement, and the caret-follows-typing behaviour NVDA gives edit fields. Add-ons mix it
# into their own controls. Part of Nvidiator Android, an unofficial port of
# NVDA to Android. Covered by the GNU General Public License, version 2.

import api
import speech
import textInfos
import ui


class EditableText(object):
	"""Mixin for objects with makeTextInfo + a caret (like CursorManager's container)."""

	def detectPossibleSelectionChange(self):
		"""Add-ons wrap this to follow selection changes (2.7)."""
		try:
			self.event_caret()
		except Exception:
			pass

	#: Set by subclasses that want typed-character announcements off by default.
	_speakTypedCharacters = True
	_speakTypedWords = True
	#: NVDA keeps its key map under this (mangled) name; add-ons copy or extend it.
	_EditableText__gestures = {}

	def _makeTextInfo(self, position):
		return self._getTextContainer().makeTextInfo(position)

	def _getTextContainer(self):
		return self

	def _lastCaretPos(self):
		return getattr(self, "_lastCaret", None)

	def _setLastCaretPos(self, info):
		try:
			self._lastCaret = (info._startOffset if hasattr(info, "_startOffset") else None)
		except Exception:
			self._lastCaret = None

	def _hasCaretMoved(self, bookmark, inTheirCallFrame=False):
		"""True when the caret is no longer at the bookmark the caller recorded."""
		if bookmark is None:
			return False
		try:
			info = self._makeTextInfo(textInfos.POSITION_CARET)
			cur = info.bookmark
			return cur != bookmark
		except Exception:
			return False

	def _caretScriptPostMovedHelper(self, speakUnit, gesture, text=None):
		try:
			info = self._makeTextInfo(textInfos.POSITION_CARET)
			if speakUnit:
				info.expand(speakUnit)
				speech.speakTextInfo(info, unit=speakUnit, reason=speech.REASON_CARET)
		except Exception:
			if text:
				ui.message(text)

	def _typingScriptHelper(self, char):
		"""One typed character: the character itself is announced when the reader is set
		to speak typed characters."""
		if not self._speakTypedCharacters:
			return
		try:
			import characterProcessing

			speech.speakSpelling(char)
		except Exception:
			pass

	def _typingWordScriptHelper(self, word):
		if not self._speakTypedWords:
			return
		if word and word.strip():
			try:
				speech.speakText(word)
			except Exception:
				pass

	def script_caret_move(self, gesture, unit=textInfos.UNIT_CHARACTER, direction=1):
		try:
			info = self._makeTextInfo(textInfos.POSITION_CARET)
			info.move(unit, direction)
			info.updateCaret()
		except Exception:
			return
		self._caretScriptPostMovedHelper(unit, gesture)

	def script_caret_newline(self, gesture):
		"""A newline was typed: the current line is spoken (NVDA's edit-field behaviour)."""
		try:
			info = self._makeTextInfo(textInfos.POSITION_CARET)
			info.expand(textInfos.UNIT_LINE)
			speech.speakTextInfo(info, unit=textInfos.UNIT_LINE, reason=speech.REASON_CARET)
		except Exception:
			pass

	def _announceSelectionChange(self):
		try:
			info = self._makeTextInfo(textInfos.POSITION_SELECTION)
			speech.speakTextInfo(info, reason=speech.REASON_SELECTION)
		except Exception:
			pass


class EditableTextWithoutAutoSelectDetection(EditableText):
	"""NVDA's variant that does not guess selection changes after typing."""
	pass


class EditableTextWithAutoSelectDetection(EditableText):
	pass
