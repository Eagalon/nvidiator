# Nvidiator Android: NVDA's ui module for add-ons, speaking through the Android service and
# drawing real dialogs on the screen. Part of the unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
from nvidiator import androidApi as _a  # noqa: F401


def _say(text):
	import speech

	speech.speakMessage(str(text))


def message(text, *args, **kwargs):
	# The Speech Viewer shows every spoken message while it is open.
	try:
		import speechViewer

		speechViewer.logSpeech(text)
	except Exception:
		pass

	_say(text)


def reviewMessage(text, *args, **kwargs):
	_say(text)


def _htmlToText(html):
	"""HTML markup ko readable text banata hai: tags hatate hai, block tags new lines
	dete hai, entities badalte hai. Speech history aur aise hi messages padhne ke liye."""
	import html as _html
	import re

	s = str(html or "")
	if "<" not in s:
		return s
	s = re.sub(r"(?i)<\s*(br|/p|/div|/li|/h[1-6]|/tr)\s*/?>", "\n", s)
	s = re.sub(r"(?i)<li[^>]*>", "• ", s)
	s = re.sub(r"<[^>]+>", "", s)
	s = _html.unescape(s)
	s = re.sub(r"[ \t]+", " ", s)
	s = re.sub(r"\n{3,}", "\n\n", s)
	return s.strip()


def browseableMessage(message, title=None, *args, **kwargs):
	"""NVDA's browseable message: the text opens in a real, scrollable reader window with
	a Close button, exactly what the Speech History add-on (and every add-on that shows
	HTML output) expects. isHtml is accepted and rendered as readable text."""
	title = title or "Message"
	if kwargs.get("isHtml") and _a._service is not None:
		try:
			_a.showMarkdownHelp(str(title), str(message or ""), True)
			return None
		except Exception:
			pass
	import wx

	text = _htmlToText(message) if kwargs.get("isHtml") else str(message or "")
	if not text:
		text = "(empty message)"
	title = title or "Message"
	dlg = wx.Dialog(None, title=title)
	main = wx.BoxSizer(wx.VERTICAL)
	field = wx.TextCtrl(dlg, value=text, style=wx.TE_MULTILINE | wx.TE_READONLY)
	field.SetValue(text)
	main.Add(field, proportion=1, flag=wx.ALL | wx.EXPAND, border=8)
	close = wx.Button(dlg, wx.ID_CANCEL, "Close")
	main.Add(close, flag=wx.ALL | wx.ALIGN_CENTER_HORIZONTAL, border=8)
	dlg.SetSizer(main)
	try:
		field.SetInsertionPoint(0)
	except Exception:
		pass
	dlg.Show()
	return None


def showProperties(properties):
	_say(" ".join(str(x) for x in (properties or []) if x))
