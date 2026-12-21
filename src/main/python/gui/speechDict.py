# Nvidiator Android: speech dictionary dialogs for add-ons.
import wx


class DictionaryDialog(wx.Dialog):
	def __init__(self, parent=None, title="", speechDict=None, *args, **kwargs):
		super().__init__(parent, title=title)
		self.speechDict = speechDict if speechDict is not None else []
		self.tempSpeechDict = self.speechDict


class DictionaryEntryDialog(wx.Dialog):
	pass
