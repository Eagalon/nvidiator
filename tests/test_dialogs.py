"""Desktop tests for the add-on dialog bridge: wx records a dialog, gui's classes behave as
NVDA's do, and autoClick stays quiet when no screen reader is running (run with Python 3.11+).

python3 tests/test_dialogs.py
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src", "main", "python"))

fails = 0
def check(label, got, want):
    global fails
    ok = got == want
    if not ok:
        fails += 1
    print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


import wx
import gui
from gui import guiHelper, nvdaControls  # noqa: F401 - the imports add-ons make must work
from gui.settingsDialogs import SettingsPanel, NVDASettingsDialog, SettingsDialog  # noqa: F401

# --- a plain dialog records its widgets --------------------------------------------------------

class Simple(wx.Dialog):
    title = "Simple"

d = Simple(None)
wx.StaticText(d, label="Name")
name = wx.TextCtrl(d, value="bob")
chk = wx.CheckBox(d, label="Enabled")
box = d.CreateSeparatedButtonSizer(wx.OK | wx.CANCEL)
d.SetSizer(wx.BoxSizer(wx.VERTICAL))
tree = d._tree()
check("dialog buttons", tree["buttons"], ["ok", "cancel"])
check("widget kinds", [w["t"] for w in tree["widgets"]], ["label", "text", "check"])
check("text value kept", tree["widgets"][1]["value"], "bob")
check("widgets enabled", [w["enabled"] for w in tree["widgets"]], [True, True, True])

# --- the action loop: values applied on OK, Cancel closes, Apply stays ------------------------

d._onAction({"kind": "value", "i": 2, "value": True})
d._onAction({"kind": "std", "b": "ok", "values": {"1": "alice"}})
check("OK applies the typed value", name.GetValue(), "alice")
check("OK checks the box", chk.GetValue(), True)
check("OK closes with its id", d.GetReturnCode(), wx.ID_OK)

d2 = Simple(None)
d2._onAction({"kind": "std", "b": "cancel", "values": {}})
check("Cancel closes", d2.GetReturnCode(), wx.ID_CANCEL)

d3 = Simple(None)
d3._onAction({"kind": "std", "b": "apply", "values": {}})
check("Apply keeps the dialog open", d3._destroyed, False)

# A handler that vetoes OK (validation) keeps the dialog open, as NVDA's dialogs do:
# SettingsDialog binds onOk itself, so the subclass only decides.
class Veto(gui.SettingsDialog):
    title = "Veto"
    def makeSettings(self, sizer):
        self.t = wx.TextCtrl(self, value="")
    def onOk(self, evt):
        if self.t.GetValue() == "":
            return  # stay open; the add-on shows its own message
        super().onOk(evt)

v = Veto(None)
v._onAction({"kind": "std", "b": "ok", "values": {"0": ""}})
check("failed validation keeps the dialog open", v._destroyed, False)
v._onAction({"kind": "std", "b": "ok", "values": {"0": "x"}})
check("fixed validation closes it", v._destroyed, True)

# --- gui pieces add-ons use -------------------------------------------------------------------

check("settings dialog class present", callable(SettingsDialog), True)
check("settings panel class present", callable(SettingsPanel), True)
check("category list for add-on panels", isinstance(NVDASettingsDialog.categoryClasses, list), True)
NVDASettingsDialog.categoryClasses.append(SettingsPanel)
check("panel appended", len(NVDASettingsDialog.categoryClasses), 3)  # AdvancedPanel and MouseSettingsPanel are NVDA's own and live here too
del NVDASettingsDialog.categoryClasses[:]

class MyPanel(SettingsPanel):
    title = "Mine"
    def makeSettings(self, sizer):
        wx.CheckBox(self, label="Option")

p = MyPanel(None)
check("panel builds one widget", len(p._widgets), 1)
check("panel widget is a check", type(p._widgets[0]).__name__, "CheckBox")

helper = guiHelper.BoxSizerHelper(p, sizer=wx.BoxSizer(wx.VERTICAL))
cb = wx.CheckBox(p, label="Via helper")
check("helper.addItem returns the control", helper.addItem(cb) is cb, True)

# mainFrame opens dialogs; with no screen reader running Show() must not pretend or crash.
class MySettings(SettingsDialog):
    title = "Opened"
    def makeSettings(self, sizer):
        wx.StaticText(self, label="hi")

opened = gui.mainFrame.popupSettingsDialog(MySettings)
check("popup returned the dialog", isinstance(opened, SettingsDialog), True)
check("popup could not draw (no service)", opened.Show(), False)

# message dialog: Yes/No buttons recorded, the id the user picks comes back
m = gui.message.MessageDialog(None, "Sure?", "Confirm", wx.YES_NO)
check("message dialog buttons", m._tree()["buttons"], ["yes", "no"])
check("message without service does not block", m.ShowModal(), wx.ID_CANCEL)
m._onAction({"kind": "std", "b": "yes", "values": {}})
check("Yes is wx.ID_YES", m.GetReturnCode(), wx.ID_YES)

# NVDA's gui.messageDialog entry point
got = gui.messageDialog(None, "Hi", "T", wx.OK | wx.CANCEL)
check("gui.messageDialog returns without a service", got, wx.ID_CANCEL)

# --- autoClick without the screen reader -------------------------------------------------------

import autoClick
check("autoClick unavailable offline", autoClick.available(), False)
check("autoClick clicks nothing offline", autoClick.findAndClick(["Skip"], "com.google.android.youtube"), False)

# --- wx's harmless unknowns --------------------------------------------------------------------

f = wx.Font(12, wx.SWISS, wx.NORMAL, wx.BOLD)
check("font keeps its size", f.GetPointSize(), 12)
check("unknown flags OR together", bool(wx.SOME_UNKNOWN_FLAG | wx.EXPAND), True)
with wx._Any(0) as ctx:
    check("stand-in works in a with block", ctx is not None, True)

print("%d failed" % fails)
sys.exit(1 if fails else 0)
