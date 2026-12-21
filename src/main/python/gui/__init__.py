# Nvidiator Android: the dialog part of NVDA's gui package - message boxes and the settings
# dialog base class add-ons subclass, drawn as forms by the Java side through wx.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Covered by the GNU General Public License, version 2.

import wx


def _isDebug():
	return False


class _ToolsMenu(wx.Menu):
	"""One of NVDA's menus that add-ons extend (Tools, Preferences, Help). It is a real
	wx.Menu: NVDA's own entries come first, in NVDA's order, and every entry an add-on
	appends, inserts or puts in a sub-menu shows in Nvidiator's NVDA menu at that place,
	sub-menus as sub-menus, as in NVDA on Windows."""

	def __init__(self, title="Tools"):
		super().__init__(title)
		self._tray = None

	def Append(self, *args, **kwargs):
		item = wx.Menu.Append(self, *args, **kwargs)
		item._handler = item._handler  # may be bound later through Bind
		# The same entry is never listed twice: an add-on that registers again (reload,
		# restart) replaces its older entry instead of piling up copies.
		label = item.GetItemLabelText() or item.GetItemLabel()
		if label and not item.IsSeparator():
			self.items[:] = [i for i in self.items if i is item or i.IsSeparator()
				or getattr(i, "_builtin", False) or i.subMenu is not None
				or (i.GetItemLabelText() or i.GetItemLabel()) != label]
		return item

	def _clearAddonRows(self):
		"""Drops every entry an add-on added (everything but NVDA's own)."""
		self.items[:] = [i for i in self.items if getattr(i, "_builtin", False)]
		for i in self.items:  # NVDA's own sub-menus (Speech dictionaries) keep only NVDA's rows
			if i.subMenu is not None:
				i.subMenu.items[:] = [x for x in i.subMenu.items if getattr(x, "_builtin", False)]

	def Bind(self, event, handler, source=None, id=-1, id2=-1, **kwargs):
		if source is None and id in (-1, None):
			return
		wx.Menu.Bind(self, event, handler, source=source, id=id)

	def _rows(self, menu=None, prefix=""):
		"""Every entry that runs something, flattened, as (item, "Sub-menu: entry")."""
		rows = []
		for it in (menu if menu is not None else self).items:
			if it.IsSeparator():
				continue
			label = it.GetItemLabelText() or it.GetItemLabel()
			full = prefix + label
			if it.subMenu is not None:
				rows.extend(self._rows(it.subMenu, full + ": "))
			elif (it._handler is not None or getattr(it, "_action", None)) and it.IsEnabled():
				rows.append((it, full))
		return rows

	@property
	def _legacy(self):
		return [dict(id=i.Id, label=l, handler=i._handler) for i, l in self._rows()]


def _label(item):
	"""The label as the user hears it: NVDA's own entries translated with NVDA's catalogue,
	the & accelerator markers removed (Android has no menu accelerators)."""
	text = item.GetItemLabel() or ""
	if getattr(item, "_builtin", False) or getattr(item, "_action", None):
		try:
			text = _(text)  # noqa: F821 - NVDA's gettext, installed by languageHandler
		except Exception:
			pass
	text = text.split("\t")[0]
	return text.replace("&&", "\0").replace("&", "").replace("\0", "&").strip()


def _tree(menu):
	"""A menu as the NVDA menu draws it: [{id, label, kind, ...}], in the menu's own order.
	kind is "item", "check" or "submenu"; NVDA's own entries also carry "action", which the
	Android side opens natively. Separators and entries with nothing behind them are left
	out, so no row is a dead tap."""
	out = []
	for it in menu.items:
		if it.IsSeparator():
			continue
		label = _label(it)
		if not label:
			continue
		if it.subMenu is not None:
			children = _tree(it.subMenu)
			if children:
				out.append(dict(id=it.Id, label=label, kind="submenu", items=children))
			continue
		action = getattr(it, "_action", None)
		if it._handler is None and not action:
			continue
		row = dict(id=it.Id, label=label, kind="check" if it.IsCheckable() else "item",
			enabled=bool(it.IsEnabled()))
		if it.IsCheckable():
			row["checked"] = bool(it.IsChecked())
		if action:
			row["action"] = action
		help_ = it.GetHelp() if hasattr(it, "GetHelp") else ""
		if help_:
			row["help"] = help_
		out.append(row)
	return out


class _SysTrayIcon:
	"""NVDA's tray icon with NVDA's menu: Preferences, Tools and Help are real menus,
	at the same places as in NVDA, so add-ons find and extend them as they do on Windows."""

	def __init__(self):
		self.menu = wx.Menu("NVDA")
		# NVDA's Preferences menu (item 0 of the NVDA menu, which add-ons such as Weather
		# Plus look up as menu.GetMenuItems()[0].GetSubMenu()).
		self.preferencesMenu = _ToolsMenu("Preferences")
		self.menu_preferences = self.preferencesMenu
		self.toolsMenu = _ToolsMenu("Tools")
		self.menu_tools = self.toolsMenu
		self.helpMenu = _ToolsMenu("Help")
		self.menu.AppendSubMenu(self.preferencesMenu, "&Preferences")
		self.menu.AppendSubMenu(self.toolsMenu, "&Tools")
		self.menu.AppendSubMenu(self.helpMenu, "&Help")
		# NVDA keeps these two on the tray icon; add-ons read and check them.
		self.menu_tools_toggleSpeechViewer = None
		self.menu_tools_toggleBrailleViewer = None

	def _menus(self):
		return (self.toolsMenu, self.preferencesMenu, self.helpMenu)

	def Bind(self, event, handler, source=None, id=-1, id2=-1, **kwargs):
		# In NVDA the tray icon is the one binding target for every menu entry.
		for m in self._menus():
			if source is not None and m._find(source) is not None:
				m.Bind(event, handler, source=source, id=id)
				return
			if source is None and id not in (-1, None) and m._find(id) is not None:
				m.Bind(event, handler, source=source, id=id)
				return
		self.toolsMenu.Bind(event, handler, source=source, id=id)

	def Unbind(self, event, source=None, id=-1, **kwargs):
		for m in self._menus():
			m.Unbind(event, source=source, id=id)

	def __getattr__(self, name):
		if name.startswith("__") and name.endswith("__"):
			raise AttributeError(name)
		return wx._Any(0)


def _menuNamed(which):
	tray = mainFrame.sysTrayIcon
	return {"preferences": tray.preferencesMenu, "help": tray.helpMenu}.get(which, tray.toolsMenu)


def menuTree(which="tools"):
	"""The whole Tools (or Preferences, Help) menu, as nested rows. Built-in Preferences
	and Help entries are drawn by the Android side, so those two answer the add-on
	entries only."""
	rows = _tree(_menuNamed(which))
	if which == "help":
		rows = [r for r in rows if not r.get("action")]
	return rows


def toolsMenuItems():
	"""[{id, label}] for the Tools-menu items that run something, sub-menus flattened."""
	out, seen = [], {}
	for item, label in mainFrame.sysTrayIcon.toolsMenu._rows():
		label = _label(item) if getattr(item, "_builtin", False) else label
		if label in seen:  # same label twice: keep one row, the newest handler
			out[seen[label]] = dict(id=item.Id, label=label)
			continue
		seen[label] = len(out)
		out.append(dict(id=item.Id, label=label))
	return out


def resetAddonToolsMenu():
	"""Called when add-ons unload: their menu entries go with them."""
	for m in mainFrame.sysTrayIcon._menus():
		try:
			m._clearAddonRows()
		except Exception:
			pass


def runToolsMenuItem(menuId):
	"""Runs the handler behind a menu item (Tools, Preferences or Help), as a click in
	NVDA's menu would. A check item flips its check first, as wx does."""
	for menu in mainFrame.sysTrayIcon._menus():
		for item, _label in menu._rows():
			if item.Id != menuId:
				continue
			if item._handler is None:
				return "That menu item is opened by Nvidiator itself."
			try:
				if item.IsCheckable():
					item.Check(not item.IsChecked())
				evt = wx.CommandEvent(menuId, None)
				try:
					evt.SetInt(1 if item.IsChecked() else 0)
				except Exception:
					pass
				item._handler(evt)
				return None
			except Exception as e:
				try:
					import logHandler

					logHandler.log.error("Menu item failed", exc_info=True)
				except Exception:
					pass
				return "That menu item stopped with an error: %s" % e
	return "That menu item is not there any more."


class _Popup:
	"""What prePopup/postPopup answer: nothing to do, but it also works in a with block."""

	def __enter__(self):
		return self

	def __exit__(self, *exc):
		return False


class _MainFrame(wx.Frame):
	"""NVDA's main frame as far as add-ons use it: a parent for dialogs, the tray icon with
	its Tools menu, and the calls around opening a dialog."""

	def __init__(self):
		wx.Frame.__init__(self, None, title="NVDA")
		self.sysTrayIcon = _SysTrayIcon()

	def Show(self, show=True):
		return True

	def prePopup(self):
		return _Popup()

	def postPopup(self):
		return _Popup()

	def Raise(self):
		pass

	def Hide(self):
		pass

	def Iconize(self, *a):
		pass

	def onSettingsCommand(self, evt=None):
		pass

	def popupSettingsDialog(self, dialog, *args, **kwargs):
		self.prePopup()
		try:
			d = dialog(self, *args, **kwargs)
		except TypeError:
			d = dialog(None, *args, **kwargs)
		d.Show()
		self.postPopup()
		return d

	def _popupSettingsDialog(self, dialog, *args, **kwargs):
		# NVDA's deprecated name; add-ons still call it.
		return self.popupSettingsDialog(dialog, *args, **kwargs)

	def __getattr__(self, name):
		if name.startswith("__") and name.endswith("__"):
			raise AttributeError(name)
		return wx._Any(0)


mainFrame = _MainFrame()


def _reloadPlugins(evt=None):
	"""Tools, Reload plugins: NVDA's command. Every add-on and app module is unloaded and
	loaded again, then NVDA says so."""
	import ui

	try:
		from nvidiator import bridge

		bridge.reboot()
	except Exception as e:
		ui.message(str(e))
		return
	# Translators: Presented when plugins (app modules and global plugins) are reloaded.
	ui.message(_("Plugins reloaded"))  # noqa: F821


def _registerBuiltInTools():
	"""NVDA's own Tools entries, with NVDA's own wording and in NVDA's order
	(gui/__init__.py, SysTrayIcon), before any add-on appends theirs. Entries that only exist
	on Windows (Braille viewer with no braille display support here, Create portable copy,
	Install NVDA, Run COM Registration Fixing tool) are left out. The ones with an action
	are opened by the Android side."""
	menu = mainFrame.sysTrayIcon.toolsMenu
	tray = mainFrame.sysTrayIcon
	for msgid, action, check in (
		("View &log", "viewLog", False),
		("&Speech viewer", "speechViewer", True),
		("&Add-on store...", "addonStore", False),
		("&Python console", "pythonConsole", False),
		("Reload plugins", None, False),
	):
		try:
			item = wx.Menu.Append(menu, wx.ID_ANY, msgid, kind=wx.ITEM_CHECK if check else wx.ITEM_NORMAL)
			item._builtin = True
			item._action = action
			if action is None:
				menu.Bind(wx.EVT_MENU, _reloadPlugins, item)
			if action == "speechViewer":
				tray.menu_tools_toggleSpeechViewer = item
		except Exception:
			pass
	# NVDA's Preferences menu, in NVDA's order: Settings..., Speech dictionaries (a
	# sub-menu add-ons such as Emoticons extend), Input gestures...
	prefs = tray.preferencesMenu
	try:
		item = wx.Menu.Append(prefs, wx.ID_ANY, "&Settings...")
		item._builtin, item._action = True, "settings"
		dicts = wx.Menu()
		d = wx.Menu.Append(dicts, wx.ID_ANY, "&Default dictionary...")
		d._builtin, d._action = True, "speechDict"
		sub = wx.Menu.AppendSubMenu(prefs, dicts, "Speech &dictionaries")
		sub._builtin = True
		item = wx.Menu.Append(prefs, wx.ID_ANY, "I&nput gestures...")
		item._builtin, item._action = True, "inputGestures"
	except Exception:
		pass


_registerBuiltInTools()


def messageBox(message, caption="Error", style=wx.OK | wx.CENTER, parent=None):
	"""NVDA's gui.messageBox: shows a real message form and answers the button pressed."""
	return wx.MessageBox(message, caption, style, parent)


def runScriptModalDialog(dialog, callback=None):
	"""Shows a dialog and waits for it, then hands the answer to callback(returnCode)."""
	rc = dialog.ShowModal()
	if callback is not None:
		callback(rc)
	return rc


def ExecAndPump(func, *args, **kwargs):
	return func(*args, **kwargs)


def isInMessageBox():
	return False


def shouldConfigProfileTriggersBeSuspended():
	return False


def showGui():
	pass


def messageDialog(parent, message, caption="", style=None, **kwargs):
	"""NVDA's gui.messageDialog: a small form with Yes/No or OK/Cancel; returns the wx id."""
	from .message import MessageDialog

	if style is None:
		style = wx.OK
	dlg = MessageDialog(parent, message, caption, style, **kwargs)
	return dlg.ShowModal()


from . import message, settingsDialogs  # noqa: E402 - after the pieces they may reference
from .settingsDialogs import SettingsDialog, SettingsPanel  # noqa: E402

def __getattr__(name):
	if name.startswith("__") and name.endswith("__"):
		raise AttributeError(name)
	# A gui submodule that has not been imported yet (guiHelper, nvdaControls, ...) must still
	# import normally; only unknown names become stand-ins.
	if name.isidentifier():
		import importlib
		import os

		here = os.path.dirname(os.path.abspath(__file__))
		if os.path.isfile(os.path.join(here, name + ".py")):
			return importlib.import_module("." + name, __name__)
	if name == "blockAction":
		# A real blockAction: add-ons stack @blockAction.when(...) over their scripts,
		# which must pass the function through, not eat it.
		from nvidiator.compat import _BlockAction
		return _BlockAction()
	return wx._Any(0)


__all__ = [
	"mainFrame",
	"messageDialog",
	"message",
	"SettingsDialog",
	"SettingsPanel",
	"settingsDialogs",
	"toolsMenuItems",
	"menuTree",
	"resetAddonToolsMenu",
	"runToolsMenuItem",
	"_isDebug",
]
