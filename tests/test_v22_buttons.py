"""2.2: the real Weather Report add-on. Settings -> "Search and add..." opens the search dialog
from inside a button handler. Its Search button must answer. Also a generic check of button
binding styles. ADDON_TARGETS=/tmp/targets python3 tests/test_v22_buttons.py"""
import json, os, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_fleet as tf
fails = 0
def check(n, ok, extra=""):
	global fails
	if not ok: fails += 1
	print(("PASS " if ok else "FAIL ") + n + ("" if ok else " " + str(extra)))

tf.fresh()
androidApi, screen = tf.setup()
androidApi.setService(screen)
import addonHandler, gui, wx
forms = []
screen.pyShowForm = lambda p: forms.append(json.loads(p))
screen.pyUpdateForm = lambda p: None
addonHandler.initialize(os.path.join(tf.HOME, "addons"))
addonHandler.installBundle(os.path.join(os.environ.get("ADDON_TARGETS", "/tmp/targets"), "weatherReport.nvda-addon"))
addonHandler.restart()
import globalPluginHandler
plug = [g for g in globalPluginHandler.runningPlugins if "weatherReport" in type(g).__module__][0]
mod = sys.modules[type(plug).__module__]
mod.geocodeSearch = lambda q: [{"name": "Karachi", "label": "Karachi, Sindh, Pakistan", "latitude": 24.8, "longitude": 67.0}]
threading.Thread(target=plug._showLocationDialog, daemon=True).start()
def wait(n, t=5):
	end = time.time() + t
	while time.time() < end and len(forms) < n: time.sleep(0.05)
wait(1)
check("settings dialog shown", len(forms) >= 1)
f = forms[0]; tok = f["token"]
ws = f["widgets"]
bi = [i for i, w in enumerate(ws) if w.get("t") == "button" and "search" in (w.get("label") or "").lower()]
check("settings has Search and add button", bool(bi), [w.get("label") for w in ws])
wx._formAction(tok, json.dumps({"kind": "button", "i": bi[0], "values": {}}))
wait(2)
check("search dialog opened from the handler", len(forms) >= 2)
f2 = forms[1]; t2 = f2["token"]; w2 = f2["widgets"]
ti = [i for i, w in enumerate(w2) if w.get("t") in ("text", "edit", "textctrl")]
print([ (i, w.get("t"), w.get("label")) for i, w in enumerate(w2)])
dlg = wx._forms[t2]
dlg.queryCtrl.SetValue("Karachi")
sb = [i for i, w in enumerate(w2) if w.get("t") == "button" and "search" in (w.get("label") or "").lower()][0]
wx._formAction(t2, json.dumps({"kind": "button", "i": sb, "values": {}}))
end = time.time() + 5
while time.time() < end and dlg.resultsList.GetCount() == 0 or (dlg.resultsList.GetCount() and dlg.resultsList.GetString(0) == "Searching..." and time.time() < end):
	time.sleep(0.05)
print("LIST", dlg.resultsList._options if hasattr(dlg.resultsList, "_options") else dlg.resultsList.__dict__)
check("Search button ran and results are listed", dlg.resultsList.GetCount() >= 1 and dlg.resultsList.GetString(0).startswith("Karachi"), [dlg.resultsList.GetString(i) for i in range(dlg.resultsList.GetCount())])

# generic binding styles
class D(wx.Dialog):
	def __init__(self):
		super().__init__(None, title="t")
		self.hits = []
		p = wx.Panel(self)
		self.b1 = wx.Button(p, label="one"); self.b2 = wx.Button(p, wx.ID_ANY, "two"); self.b3 = wx.Button(p, 12345, "three")
		self.b4 = wx.Button(p, label="four"); self.b5 = wx.Button(p, label="five"); self.b6 = wx.Button(p, label="six")
		self.b1.Bind(wx.EVT_BUTTON, lambda e: self.hits.append("lambda"))
		self.Bind(wx.EVT_BUTTON, lambda e: self.hits.append("id%s" % e.GetId()), id=12345)
		self.Bind(wx.EVT_BUTTON, lambda e: self.hits.append("src"), self.b2)
		p.Bind(wx.EVT_BUTTON, lambda e: self.hits.append("panel-" + e.GetEventObject().GetLabel()), self.b4)
		self.b5.Bind(wx.EVT_BUTTON, lambda e: (self.hits.append("skip"), e.Skip()))
		self.Bind(wx.EVT_BUTTON, lambda e: self.hits.append("parent-skip"), self.b5)
		self.b6.Bind(wx.EVT_BUTTON, self.on6)
	def on6(self, e):
		threading.Thread(target=lambda: wx.CallAfter(self.hits.append, "callafter")).start()
d = D()
threading.Thread(target=d.ShowModal, daemon=True).start()
wait(3)
f3 = forms[-1]; t3 = f3["token"]
for i, w in enumerate(f3["widgets"]):
	if w.get("t") == "button":
		wx._formAction(t3, json.dumps({"kind": "button", "i": i, "values": {}}))
time.sleep(1)
print(d.hits)
for want in ["lambda", "id12345", "src", "panel-four", "skip", "parent-skip", "callafter"]:
	check("handler " + want, want in d.hits, d.hits)
print("FAILS", fails)
print("DBG", repr(dlg.queryCtrl.GetValue()), dlg._binds[:3], [ (b[0].name, b[2]) for b in dlg._binds], dlg._handlersFor(wx.EVT_BUTTON, widget=dlg._widgets[sb], id=dlg._widgets[sb].Id))
time.sleep(1)
print("DBG2", dlg.resultsList.GetCount(), dlg.resultsList.__dict__.keys(), wx._mainLoopQueue)
dlg._onSearch(None); time.sleep(1.5)
print("DBG3", dlg.resultsList.GetCount(), dlg.resultsList.GetStrings() if hasattr(dlg.resultsList,"GetStrings") else "")
dlg.resultsList.Set(["a","b"]); print("DBG4", dlg.resultsList.GetCount(), dlg.resultsList._options)
import inspect; print(inspect.getsource(type(dlg.resultsList).Set)[:600], type(dlg.resultsList).__mro__)
sys.exit(1 if fails else 0)
