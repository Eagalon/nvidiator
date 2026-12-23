"""NVDA menu placement, as in NVDA on Windows: NVDA's own Tools entries first in NVDA's order,
then what add-ons append under Tools, Preferences or Help, sub-menus as sub-menus, and add-on
settings panels as categories of NVDA's Settings dialog (no separate add-on settings menu).
Runs every bundled add-on from ADDON_TARGETS plus a small EasyTTS-style test add-on.

ADDON_TARGETS=/tmp/targets python3 tests/test_menu_placement.py
"""
import glob, json, os, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ADDON_TARGETS", "/tmp/targets")
os.environ["FLEET_HOME"] = "/tmp/menu-home"
import test_fleet as tf

fails = 0


def check(label, ok, extra=""):
	global fails
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ("" if ok else "  " + str(extra)))


EASY = '''
import globalPluginHandler, gui, wx, ui
from gui import guiHelper, settingsDialogs

class EasyTTSPanel(settingsDialogs.SettingsPanel):
	title = "EasyTTS"
	def makeSettings(self, sizer):
		h = guiHelper.BoxSizerHelper(self, sizer=sizer)
		self.cb = h.addItem(wx.CheckBox(self, label="Speak faster"))
	def onSave(self):
		pass

class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	def __init__(self):
		super().__init__()
		settingsDialogs.NVDASettingsDialog.categoryClasses.append(EasyTTSPanel)
		tray = gui.mainFrame.sysTrayIcon
		self.prefItem = tray.preferencesMenu.Append(wx.ID_ANY, "EasyTTS &voices...")
		tray.Bind(wx.EVT_MENU, self.onVoices, self.prefItem)
		sub = wx.Menu()
		self.toolItem = sub.Append(wx.ID_ANY, "Say &hello")
		tray.Bind(wx.EVT_MENU, self.onHello, self.toolItem)
		self.subItem = tray.toolsMenu.AppendSubMenu(sub, "&EasyTTS")
		self.helpItem = tray.helpMenu.Append(wx.ID_ANY, "EasyTTS help")
		tray.Bind(wx.EVT_MENU, self.onHello, self.helpItem)
	def onVoices(self, evt):
		ui.message("voices opened")
	def onHello(self, evt):
		ui.message("hello from EasyTTS")
	def terminate(self):
		try:
			settingsDialogs.NVDASettingsDialog.categoryClasses.remove(EasyTTSPanel)
		except ValueError:
			pass
		tray = gui.mainFrame.sysTrayIcon
		tray.toolsMenu.Remove(self.subItem)
		tray.preferencesMenu.Remove(self.prefItem)
		tray.helpMenu.Remove(self.helpItem)
'''


def makeEasy(path):
	with zipfile.ZipFile(path, "w") as z:
		z.writestr("manifest.ini", 'name = easyTTS\nsummary = "EasyTTS"\ndescription = "test"\nauthor = "t"\nversion = 1.0\nminimumNVDAVersion = 2019.3\nlastTestedNVDAVersion = 2025.3\n')
		z.writestr("globalPlugins/easyTTS.py", EASY)


def labels(rows, prefix=""):
	out = []
	for r in rows:
		if r.get("kind") == "submenu":
			out.append(prefix + r["label"] + " >")
			out += labels(r["items"], prefix + r["label"] + ": ")
		else:
			out.append(prefix + r["label"])
	return out


def find(rows, label):
	for r in rows:
		if r["label"] == label:
			return r
		if r.get("kind") == "submenu":
			x = find(r["items"], label)
			if x:
				return x


tf.fresh()
androidApi, screen = tf.setup()
targets = os.environ["ADDON_TARGETS"]
makeEasy(os.path.join("/tmp", "easyTTS.nvda-addon"))
tf.BUNDLES = [os.path.basename(p)[:-11] for p in sorted(glob.glob(os.path.join(targets, "*.nvda-addon")))]
running, failedList = tf.installAll(androidApi, screen)
import addonHandler
addonHandler.installBundle("/tmp/easyTTS.nvda-addon")
addonHandler.restart()
running = set(addonHandler._running.keys())
print("RUNNING", len(running), sorted(running))
print("FAILED", failedList)

import gui
from nvidiator import bridge

tools = json.loads(bridge.menuTreeJson("tools"))
prefs = json.loads(bridge.menuTreeJson("preferences"))
help_ = json.loads(bridge.menuTreeJson("help"))
print("TOOLS", json.dumps(labels(tools), ensure_ascii=False))
print("PREFERENCES(add-ons)", json.dumps(labels(prefs), ensure_ascii=False))
print("HELP(add-ons)", json.dumps(labels(help_), ensure_ascii=False))

builtin = [r["label"] for r in tools if r.get("action") or r["label"] == "Reload plugins"]
check("NVDA's Tools entries first, NVDA order", [r["label"] for r in tools[:5]] == ["View log", "Speech viewer", "Add-on store...", "Python console", "Reload plugins"], [r["label"] for r in tools[:6]])
check("EasyTTS submenu under Tools", (find(tools, "EasyTTS") or {}).get("kind") == "submenu")
check("EasyTTS item under Preferences", find(prefs, "EasyTTS voices...") is not None, labels(prefs))
check("EasyTTS item under Help", find(help_, "EasyTTS help") is not None, labels(help_))
check("NVDA's Preferences entries in NVDA order", [r["label"] for r in prefs[:3]] == ["Settings...", "Speech dictionaries", "Input gestures..."], labels(prefs))

screen.spoken.clear()
hello = find(tools, "Say hello")
r = json.loads(bridge.runToolsMenuItem(hello["id"])) if hello else {}
check("Tools > EasyTTS > Say hello runs", any("hello from EasyTTS" in s for s in screen.spoken), (r, screen.spoken[-3:]))
screen.spoken.clear()
v = find(prefs, "EasyTTS voices...")
bridge.runToolsMenuItem(v["id"]) if v else None
check("Preferences > EasyTTS voices runs", any("voices opened" in s for s in screen.spoken), screen.spoken[-3:])

panels = json.loads(bridge.addonSettingsPanels()) if hasattr(bridge, "addonSettingsPanels") else None
print("SETTINGS CATEGORIES (add-ons)", panels if panels is None else [p.get("title") for p in panels])
if panels is not None:
	check("EasyTTS panel is a Settings category", any(p.get("title") == "EasyTTS" for p in panels))

# reload plugins three times: menus must not grow, entries come back
n = len(labels(tools)), len(labels(prefs))
for _ in range(3):
	bridge.reboot()
t2 = json.loads(bridge.menuTreeJson("tools")); p2 = json.loads(bridge.menuTreeJson("preferences"))
check("menus stable after 3 reloads", (len(labels(t2)), len(labels(p2))) == n, ((len(labels(t2)), len(labels(p2))), n))

# disabling an add-on takes its entries away
import json as _j
try:
	addonHandler.remove("easyTTS", True)
except Exception as e:
	print("remove err", e)
addonHandler.restart()
t3 = json.loads(bridge.menuTreeJson("tools")); p3 = json.loads(bridge.menuTreeJson("preferences"))
check("removed add-on's entries gone", find(t3, "EasyTTS") is None and find(p3, "EasyTTS voices...") is None, labels(t3))
print("FAILS=%d" % fails)
sys.exit(1 if fails else 0)
