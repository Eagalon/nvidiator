# Nvidiator Android: gui.guiHelper - the small helpers NVDA's dialogs and add-ons use.
# Layout itself is done by the Android side; these record structure.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.

BORDER_FOR_DIALOGS = 11

SPACE_BETWEEN_ASSOCIATED_CONTROL_HORIZONTAL = 10
SPACE_BETWEEN_ASSOCIATED_CONTROL_VERTICAL = 5
SPACE_BETWEEN_BUTTONS_VERTICAL = 7
SPACE_BETWEEN_BUTTONS_HORIZONTAL = 7
SPACE_BETWEEN_VERTICAL_DIALOG_ITEMS = 10


def associateElements(firstElement, secondElement):
	return firstElement


class LabeledControlHelper:
	def __init__(self, parent, labelText, wxCtrlClass, **kwargs):
		import wx
		self._sizer = wx.BoxSizer(wx.HORIZONTAL)
		self._label = wx.StaticText(parent, label=labelText)
		self._ctrl = wxCtrlClass(parent, **kwargs)
		if isinstance(labelText, str) and not (getattr(self._ctrl, "_label", "") or ""):
			self._ctrl._label = labelText
		self._sizer.Add(self._label)
		self._sizer.Add(self._ctrl)

	@property
	def control(self):
		return self._ctrl

	@property
	def sizer(self):
		return self._sizer



import abc


from nvidiator.metas import SIPABCMeta  # noqa: E402,F401


class BoxSizerHelper:
	def __init__(self, parent, sizer=None, orientation=None, parentSizer=None):
		self.parent = parent
		self.sizer = sizer

	def addItem(self, item, **kwargs):
		"""Records the item in the sizer. A ButtonHelper stands in for its row sizer,
		as NVDA's helper does, so an add-on can add it straight in."""
		if item is not None and getattr(item, "__class__", None).__name__ == "ButtonHelper":
			if self.sizer is not None and getattr(item, "sizer", None) is not None:
				try:
					self.sizer.Add(item.sizer, **kwargs)
				except Exception:
					pass
			return item
		if self.sizer is not None and item is not None:
			try:
				self.sizer.Add(item, **kwargs)
			except Exception:
				pass
		return item

	def addLabeledControl(self, label, controlClass, **kwargs):
		"""Creates the control with a real static label above it, as NVDA's helper does.
		The label is a control too, so Android announces it before the control."""
		item = controlClass(self.parent, **kwargs)
		try:
			import wx

			if isinstance(label, str):
				text = getattr(item, "_label", "") or ""
				item._label = label if not text else text
				try:
					l = wx.StaticText(self.parent, label=label)
					l._label = label
					self._labels = getattr(self, "_labels", [])
					self._labels.append(l)
				except Exception:
					pass
		except Exception:
			pass
		setattr(self, "labeled_%d" % id(item), item)
		return item

	def addDialogDismissButtons(self, buttons, **kwargs):
		"""OK/Cancel (and friends) for a helper-built dialog: the dialog's own standard
		buttons. NVDA's helper creates a ButtonSizer; our dialog derives its buttons from
		the flags, so the dialog alone is enough."""
		if getattr(buttons, "__class__", None).__name__ == "ButtonHelper":
			# NVDA hands the helper back, so `helper = x.addDialogDismissButtons(ButtonHelper(...))`
			# followed by helper.addButton(...) works.
			self.addItem(buttons, **kwargs)
			return buttons
		try:
			import wx

			dlg = self.parent
			if hasattr(dlg, "_stdButtons"):
				names = []
				if buttons & getattr(wx, "NO", 8):
					names = ["yes", "no"]
				else:
					if buttons & wx.OK:
						names.append("ok")
					if buttons & wx.APPLY:
						names.append("apply")
					if buttons & wx.CLOSE:
						names.append("close")
					if buttons & wx.CANCEL:
						names.append("cancel")
				dlg._stdButtons = names or ["ok", "cancel"]
		except Exception:
			pass
		return None

	def addDialogControls(self):
		return self.sizer

	def __getattr__(self, name):
		if name.startswith("_"):
			raise AttributeError(name)
		from wx import _Any
		return _Any(0)


class ButtonHelper:
	"""A row of buttons, as NVDA's guiHelper.ButtonHelper: addButton creates real buttons
	and the sizer property hands the row to a sizer, so the buttons really show."""

	def __init__(self, orientation=0):
		try:
			import wx

			if orientation == 0:
				orientation = wx.HORIZONTAL
			self._sizer = wx.BoxSizer(orientation)
		except Exception:
			self._sizer = None
		self.buttons = []

	def addButton(self, parent, id=-1, label="", **kwargs):
		import wx

		b = wx.Button(parent, id, label, **kwargs)
		self.buttons.append(b)
		if self._sizer is not None:
			self._sizer.Add(b)
		return b

	@property
	def sizer(self):
		return self._sizer


def __getattr__(name):
	if name.startswith("_"):
		raise AttributeError(name)
	from wx import _Any
	return _Any(0)
