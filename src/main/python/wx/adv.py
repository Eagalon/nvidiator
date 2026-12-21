# Nvidiator Android: wx submodule. Part of Nvidiator Android; GNU General Public License, version 2.
import wx


class NotificationMessage:
	def __init__(self, title="", message="", parent=None, flags=0):
		self._t, self._m = title, message

	def SetTitle(self, t):
		self._t = t

	def SetMessage(self, m):
		self._m = m

	def Show(self, timeout=0):
		try:
			import ui

			ui.message("%s. %s" % (self._t, self._m) if self._t else str(self._m))
		except Exception:
			pass
		return True

	def Close(self):
		return True

	def SetFlags(self, f):
		pass


class AboutDialogInfo:
	def __init__(self):
		self.Name = ""
		self.Version = ""
		self.Description = ""
		self.Copyright = ""
		self.WebSite = ("", "")
		self.Developers = []
		self.License = ""

	def SetName(self, v): self.Name = v
	def SetVersion(self, v, long=""): self.Version = v
	def SetDescription(self, v): self.Description = v
	def SetCopyright(self, v): self.Copyright = v
	def SetWebSite(self, url, desc=""): self.WebSite = (url, desc)
	def AddDeveloper(self, d): self.Developers.append(d)
	def SetLicence(self, v): self.License = v
	SetLicense = SetLicence
	def SetIcon(self, v): pass


def AboutBox(info, parent=None):
	text = "%s %s\n%s\n%s" % (info.Name, info.Version, info.Description, info.Copyright)
	wx.MessageBox(text.strip(), "About %s" % info.Name)


class CommandLinkButton(wx.Button):
	def __init__(self, parent, id=-1, mainLabel="", note="", *args, **kwargs):
		super().__init__(parent, id, mainLabel)
		self._note = note

	def SetNote(self, n):
		self._note = n

	def GetNote(self):
		return self._note


class DatePickerCtrl(wx.TextCtrl):
	"""Real date picker backed by Android's native DatePickerDialog that returns wx.DateTime."""

	def __init__(self, parent, id=-1, dt=None, pos=None, size=None, style=0, validator=None, name=""):
		initial = dt.FormatISODate() if isinstance(dt, wx.DateTime) else wx.DateTime.Today().FormatISODate()
		super().__init__(parent, id=id, value=initial, pos=pos, size=size, style=style, name=name)

	def _kind(self):
		return "datepicker"

	def GetValue(self):
		raw = super().GetValue()
		return wx.DateTime.parse(raw)

	def SetValue(self, dt):
		if isinstance(dt, wx.DateTime):
			super().SetValue(dt.FormatISODate())
		else:
			super().SetValue(str(dt or ""))

	def _setValue(self, v):
		self.SetValue(v)


GenericDatePickerCtrl = DatePickerCtrl
DP_DEFAULT = 0
DP_SPIN = 1
DP_DROPDOWN = 2
DP_SHOWCENTURY = 4
DP_ALLOWNONE = 8
EVT_DATE_CHANGED = getattr(wx, 'EVT_TEXT', None)


class TimePickerCtrl(wx.TextCtrl):
	pass


class EditableListBox(wx.ListBox):
	pass


class Sound:
	def __init__(self, *a):
		pass

	def Play(self, flags=0):
		return True

	@staticmethod
	def Stop():
		pass

	def IsOk(self):
		return True


def __getattr__(name):
	if name.startswith("__") and name.endswith("__"):
		raise AttributeError(name)
	import wx
	return getattr(wx, name)
