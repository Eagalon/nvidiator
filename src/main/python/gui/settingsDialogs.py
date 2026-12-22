# Nvidiator Android: NVDA's gui.settingsDialogs, the base classes add-ons subclass for their own
# settings windows. The behaviour follows NVDA's: makeSettings fills the sizer, onOk/onCancel
# close the dialog, Apply stays open. The widgets are drawn by the Java side through wx.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Covered by the GNU General Public License, version 2.

import wx


class SettingsDialog(wx.Dialog):
	"""One add-on settings dialog: settings controls plus OK and Cancel (and optionally Apply).

	Subclasses set L{title}, override L{makeSettings} to add the controls, and may extend
	L{onOk}, L{onCancel} or L{onApply}.
	"""

	title = ""
	helpId = ""
	_instances = {}

	def __init__(self, parent, resizeable=False, hasApplyButton=False,
			settingsSizerOrientation=wx.VERTICAL, multiInstanceAllowed=False, buttons=None):
		if buttons is None:
			buttons = {wx.OK, wx.CANCEL, wx.HELP}
		super().__init__(parent, title=self.title or type(self).__name__)
		self.hasApply = hasApplyButton or (wx.APPLY in buttons)
		self.mainSizer = wx.BoxSizer(wx.VERTICAL)
		self.settingsSizer = wx.BoxSizer(settingsSizerOrientation)
		self.makeSettings(self.settingsSizer)
		self.mainSizer.Add(self.settingsSizer, proportion=1, flag=wx.ALL | wx.EXPAND, border=8)
		flag = 0
		for b in buttons:
			flag |= b
		if hasApplyButton:
			flag |= wx.APPLY
		self.mainSizer.Add(self.CreateSeparatedButtonSizer(flag), flag=wx.EXPAND)
		self.SetSizer(self.mainSizer)
		self.Bind(wx.EVT_BUTTON, self.onOk, id=wx.ID_OK)
		self.Bind(wx.EVT_BUTTON, self.onCancel, id=wx.ID_CANCEL)
		self.Bind(wx.EVT_BUTTON, self.onClose, id=wx.ID_CLOSE)
		self.Bind(wx.EVT_BUTTON, self.onApply, id=wx.ID_APPLY)
		self.Bind(wx.EVT_BUTTON, self.onHelp, id=wx.ID_HELP)
		self.postInit()

	def makeSettings(self, sizer):
		"""Populate the dialog with settings controls. Subclasses must override this."""
		raise NotImplementedError

	def EnableApply(self, enable=True):
		pass

	def DisableApply(self):
		pass

	def isValid(self):
		return True

	def postInit(self):
		"""Called after the dialog has been created. Sub-classes may override this."""

	def onOk(self, evt):
		"""Take action in response to OK. Sub-classes may extend this method; the base
		method always closes the dialog."""
		self.DestroyLater()
		self.SetReturnCode(wx.ID_OK)
		# Add-on dialogs save their settings in onOk; write them to the phone now (7.5).
		_saveConfigNow()

	def onCancel(self, evt):
		self.DestroyLater()
		self.SetReturnCode(wx.ID_CANCEL)

	def onClose(self, evt):
		self.DestroyLater()
		self.SetReturnCode(wx.ID_CLOSE)

	def onApply(self, evt):
		self.postInit()
		self.SetReturnCode(wx.ID_APPLY)

	def onHelp(self, evt=None):
		"""The Help button: a real popup with this dialog's help text. Subclasses may
		extend it; the base shows the dialog title with no text rather than nothing."""
		try:
			wx.MessageBox("Help for %s" % (self.title or type(self).__name__), "Help")
		except Exception:
			pass


class AddOnSettingsHost(SettingsDialog):
	"""Shows one add-on's settings panel as its own dialog, the way NVDA's Settings dialog
	shows its categories: OK runs the panel's onSave and stays open when saving fails;
	Cancel changes nothing."""

	def __init__(self, panelCls):
		self._panelCls = panelCls
		self._panel = None
		self.title = getattr(panelCls, "title", "") or "Add-on settings"
		super().__init__(None)

	def makeSettings(self, sizer):
		self._panel = self._panelCls(self)
		activated = getattr(self._panel, "onPanelActivated", None)
		if callable(activated):
			try:
				activated()
			except Exception:
				import logHandler
				logHandler.log.error("Add-on panel onPanelActivated failed", exc_info=True)
		post = getattr(self._panel, "postInit", None)
		if callable(post):
			try:
				post()
			except Exception:
				import logHandler
				logHandler.log.error("Add-on panel postInit failed", exc_info=True)

	def onHelp(self, evt=None):
		text, is_html = self._helpContent()
		try:
			from nvidiator import androidApi
			if androidApi._service is not None and text:
				androidApi.showMarkdownHelp(f"{self.title or 'Add-on'} Help", text, is_html)
				return
		except Exception:
			pass
		try:
			wx.MessageBox(text or "No help is available for these settings.", "Help")
		except Exception:
			pass

	def _helpContent(self):
		"""Returns (content, is_html) for the add-on's documentation (preserving Markdown/HTML)."""
		try:
			import os
			mod = getattr(self._panelCls, "__module__", "") or ""
			m = __import__(mod, fromlist=["__doc__"]) if mod else None
			if m is not None:
				d = os.path.dirname(os.path.abspath(getattr(m, "__file__", "") or ""))
				cands = []
				for base in (d, os.path.dirname(d), os.path.dirname(os.path.dirname(d))):
					docdir = os.path.join(base, "doc")
					if os.path.isdir(docdir):
						langs = sorted(os.listdir(docdir))
						for lang in ("en",) + tuple(x for x in langs if x != "en"):
							for name in ("readme.md", "readme.html", "readme.txt"):
								cands.append(os.path.join(docdir, lang, name))
					for name in ("readme.md", "README.md", "readme.html"):
						cands.append(os.path.join(base, name))
				for cand in cands:
					if os.path.isfile(cand):
						with open(cand, encoding="utf-8", errors="replace") as f:
							body = f.read().strip()
						if body:
							return body, cand.lower().endswith(".html")
		except Exception:
			pass
		return (getattr(self._panelCls, "panelDescription", "") or ""), False

	def _helpText(self):
		"""The add-on's own documentation for this panel, found next to its code."""
		try:
			import os

			mod = getattr(self._panelCls, "__module__", "") or ""
			m = __import__(mod, fromlist=["__doc__"]) if mod else None
			if m is not None:
				d = os.path.dirname(os.path.abspath(getattr(m, "__file__", "") or ""))
				cands = []
				for base in (d, os.path.dirname(d), os.path.dirname(os.path.dirname(d))):
					docdir = os.path.join(base, "doc")
					if os.path.isdir(docdir):
						langs = sorted(os.listdir(docdir))
						for lang in ("en",) + tuple(x for x in langs if x != "en"):
							for name in ("readme.md", "readme.html", "readme.txt"):
								cands.append(os.path.join(docdir, lang, name))
					for name in ("readme.md", "readme.html"):
						cands.append(os.path.join(base, name))
				for cand in cands:
					if os.path.isfile(cand):
						with open(cand, encoding="utf-8", errors="replace") as f:
							body = f.read()
						import re

						if cand.endswith(".html"):
							body = re.sub(r"<[^>]+>", " ", body)
							body = re.sub(r"[ \t]+", " ", body)
						body = body.strip()
						if len(body) > 200:
							return body[:3500]
		except Exception:
			pass
		return getattr(self._panelCls, "panelDescription", "") or ""

	def _savePanel(self):
		"""NVDA's order (MultiCategorySettingsDialog._doSave): isValid, onSave, postSave. Then
		the settings are written to the phone at once (7.5): on Android the app can be closed
		at any time, so waiting for the timer or for exit could lose the change."""
		valid = getattr(self._panel, "isValid", None)
		if callable(valid):
			try:
				if valid() is False:
					return False
			except Exception:
				import logHandler
				logHandler.log.error("Add-on panel isValid failed", exc_info=True)
		save = getattr(self._panel, "onSave", None)
		if callable(save):
			try:
				save()
			except Exception as e:
				import logHandler
				logHandler.log.error("Add-on panel onSave failed", exc_info=True)
				try:
					import ui
					ui.message("Could not save: %s" % e)
				except Exception:
					pass
				return False  # keep the dialog open, as NVDA does when saving fails
		post = getattr(self._panel, "postSave", None)
		if callable(post):
			try:
				post()
			except Exception:
				import logHandler
				logHandler.log.error("Add-on panel postSave failed", exc_info=True)
		_saveConfigNow()
		return True

	def onOk(self, evt):
		if not self._savePanel():
			return
		self._closePanel()
		super().onOk(evt)

	def onApply(self, evt):
		self._savePanel()

	def onCancel(self, evt):
		self._closePanel()
		super().onCancel(evt)

	def _closePanel(self):
		# NVDA destroys the panel with its dialog; the next open builds a fresh one from the
		# saved settings, so it always shows what was saved.
		try:
			from nvidiator import bridge
			for k, v in list(bridge._openPanelHosts.items()):
				if v is self:
					bridge._openPanelHosts.pop(k, None)
		except Exception:
			pass
		self._destroyed = True


def _saveConfigNow():
	"""Writes NVDA's configuration to disk right away (pre_configSave and post_configSave
	run, as when NVDA saves its configuration)."""
	try:
		import config
		config.conf.save()
	except Exception:
		try:
			import logHandler
			logHandler.log.error("Settings could not be saved", exc_info=True)
		except Exception:
			pass


class PanelList(list):
	"""The add-on panels in the settings dialog. Add-ons insert theirs next to a named one
	(objLocTones sits above AdvancedPanel, for instance); when that panel is not installed,
	the row simply goes to the end instead of raising, so the settings still open."""

	def index(self, item, *args):
		try:
			return super().index(item, *args)
		except ValueError:
			return len(self)


class NVDASettingsDialog:
	"""NVDA's category settings dialog: add-ons append their panels to categoryClasses; the
	categories themselves are drawn by Nvidiator's own settings screen."""

	categoryClasses = PanelList()


class SettingsPanel(wx.Panel):
	"""A panel of settings, as used inside NVDA's own settings categories."""

	title = ""
	panelDescription = ""

	def __init__(self, parent):
		super().__init__(parent)
		self.mainSizer = wx.BoxSizer(wx.VERTICAL)
		self.settingsSizer = wx.BoxSizer(wx.VERTICAL)
		self.makeSettings(self.settingsSizer)
		self.mainSizer.Add(self.settingsSizer, flag=wx.ALL | wx.EXPAND)
		self.SetSizer(self.mainSizer)

	def makeSettings(self, sizer):
		raise NotImplementedError

	def onPanelActivated(self):
		self.Show()

	def onPanelDeactivated(self):
		self.Hide()

	def onSave(self):
		pass

	def onDiscard(self):
		pass

	def isValid(self):
		return True

	def postSave(self):
		pass


def __getattr__(name):
	"""Unknown names in gui.settingsDialogs are stand-ins, as add-ons expect."""
	if name.startswith("__") and name.endswith("__"):
		raise AttributeError(name)
	return wx._Any(0)

#: NVDA's own panels: objLocTones places its own above AdvancedPanel and replaces
#: MouseSettingsPanel with a tracking-aware one, so both must exist exactly as in NVDA.
class _ReaderPanel(SettingsPanel):
	"""Base for panels whose values live in the reader's own prefs (shared with the
	Android settings screen), so every control has one real effect."""

	def _get(self, key, default=""):
		try:
			from nvidiator import androidApi

			v = androidApi.getPref(key)
			return v if v else default
		except Exception:
			return default

	def _set(self, key, value):
		try:
			from nvidiator import androidApi

			return androidApi.setPref(key, value)
		except Exception:
			return False


class AdvancedPanel(_ReaderPanel):
	"""Real advanced settings: explore by touch, audio ducking and the sound volume.
	Every value reaches the reader service immediately and is stored for good."""
	title = "Advanced"
	panelDescription = "advanced reader behaviour"

	def makeSettings(self, sizer):
		self._cbTouch = wx.CheckBox(self, label="Explore by touch (touch navigation)")
		self._cbTouch.SetValue(self._get("exploreByTouch", "true") == "true")
		sizer.Add(self._cbTouch)
		self._cbDuck = wx.CheckBox(self, label="Duck other audio while speaking")
		self._cbDuck.SetValue(self._get("audioDucking", "true") == "true")
		sizer.Add(self._cbDuck)
		try:
			sizer.Add(wx.StaticText(self, label="Sound volume (0-100)"))
		except Exception:
			pass
		self._vol = wx.Slider(self, value=int(self._get("soundVolume", "100") or "100"),
			minValue=0, maxValue=100, style=wx.SL_HORIZONTAL)
		sizer.Add(self._vol)

	def onSave(self):
		ok1 = self._set("exploreByTouch", "true" if self._cbTouch.GetValue() else "false")
		ok2 = self._set("audioDucking", "true" if self._cbDuck.GetValue() else "false")
		ok3 = self._set("soundVolume", int(self._vol.GetValue()))
		if not (ok1 and ok2 and ok3):
			raise ValueError("The reader service is not running, so the settings could not be applied")


class MouseSettingsPanel(_ReaderPanel):
	"""Real mouse settings (used when a mouse is connected): the reader follows the
	pointer, and the pointer speed maps onto Android's own pointer speed."""
	title = "Mouse"
	panelDescription = "settings for a connected mouse"

	def makeSettings(self, sizer):
		self._cbFollow = wx.CheckBox(self, label="Speak the object under the mouse pointer")
		self._cbFollow.SetValue(self._get("mouseFollow", "false") == "true")
		sizer.Add(self._cbFollow)
		try:
			sizer.Add(wx.StaticText(self, label="Pointer speed (1-20)"))
		except Exception:
			pass
		self._speed = wx.SpinCtrl(self, name="mouseSpeed", min=1, max=20,
			initial=max(1, min(20, int(self._get("mouseSpeed", "11") or "11"))))
		sizer.Add(self._speed)

	def onSave(self):
		ok1 = self._set("mouseFollow", "true" if self._cbFollow.GetValue() else "false")
		ok2 = self._set("mouseSpeed", int(self._speed.GetValue()))
		if not (ok1 and ok2):
			raise ValueError("The reader service is not running, so the settings could not be applied")


NVDASettingsDialog.categoryClasses.append(AdvancedPanel)
NVDASettingsDialog.categoryClasses.append(MouseSettingsPanel)


class DocumentFormattingPanel(SettingsPanel):
	"""Official NVDA Document Formatting settings category."""
	title = "Document Formatting"
	panelDescription = "Choose which formatting and document elements Nvidiator announces."
	_exposeInAndroidSettings = True

	def makeSettings(self, sizer):
		import config
		import documentFormatting  # noqa: F401
		df = config.conf["documentFormatting"]
		self._cbs = {}
		items = [
			("reportFontName", "Font name"),
			("reportFontSize", "Font size"),
			("reportFontAttributes", "Font attributes"),
			("reportSpellingErrors", "Spelling errors"),
			("reportHeadings", "Headings"),
			("reportLinks", "Links"),
			("reportLists", "Lists"),
			("reportTables", "Tables"),
			("reportTableCellCoords", "Cell coordinates"),
			("reportBlockQuotes", "Block quotes"),
			("reportLandmarks", "Landmarks and regions"),
			("reportClickable", "Clickable"),
			("reportEmphasis", "Emphasis"),
			("reportHighlight", "Highlighted"),
		]
		for key, label in items:
			cb = wx.CheckBox(self, label=label)
			cb.SetValue(bool(df.get(key, False)))
			sizer.Add(cb)
			self._cbs[key] = cb

	def onSave(self):
		import config
		df = config.conf["documentFormatting"]
		for key, cb in self._cbs.items():
			df[key] = bool(cb.GetValue())
		config.save()


class ObjectPresentationPanel(SettingsPanel):
	"""Official NVDA Object Presentation settings category."""
	title = "Object Presentation"
	panelDescription = "Choose how Nvidiator announces control details, tooltips, and positions."
	_exposeInAndroidSettings = True

	def makeSettings(self, sizer):
		import config
		pres = config.conf.setdefault("presentation", {})
		self._cbs = {}
		items = [
			("reportTooltips", "Report tooltips", True),
			("reportHelpBalloons", "Report notifications", True),
			("reportKeyboardShortcuts", "Report object shortcut keys", True),
			("reportObjectPositionInformation", "Report object position information", True),
			("reportObjectDescriptions", "Report object descriptions", True),
			("reportDynamicContentChanges", "Report dynamic content changes", True),
		]
		for key, label, default in items:
			cb = wx.CheckBox(self, label=label)
			cb.SetValue(bool(pres.get(key, default)))
			sizer.Add(cb)
			self._cbs[key] = cb

	def onSave(self):
		import config
		pres = config.conf.setdefault("presentation", {})
		for key, cb in self._cbs.items():
			pres[key] = bool(cb.GetValue())
		config.save()


class AudioPanel(_ReaderPanel):
	"""Official NVDA Audio settings category."""
	title = "Audio"
	panelDescription = "Control Nvidiator sound volume and audio ducking."
	_exposeInAndroidSettings = True

	def makeSettings(self, sizer):
		self._cbDuck = wx.CheckBox(self, label="Audio ducking (lower other apps while speaking)")
		self._cbDuck.SetValue(self._get("audioDucking", "true") == "true")
		sizer.Add(self._cbDuck)
		sizer.Add(wx.StaticText(self, label="Nvidiator sound volume (0-100)"))
		self._vol = wx.Slider(self, value=int(self._get("soundVolume", "100") or "100"),
			minValue=0, maxValue=100, style=wx.SL_HORIZONTAL)
		sizer.Add(self._vol)

	def onSave(self):
		self._set("audioDucking", "true" if self._cbDuck.GetValue() else "false")
		self._set("soundVolume", int(self._vol.GetValue()))


NVDASettingsDialog.categoryClasses.append(DocumentFormattingPanel)
NVDASettingsDialog.categoryClasses.append(ObjectPresentationPanel)
NVDASettingsDialog.categoryClasses.append(AudioPanel)
