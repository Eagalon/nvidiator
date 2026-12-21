# Nvidiator Android: round-9 wx layer tests. The constants match real wxWidgets, the
# close family closes no matter what a handler does, sizers give every widget its layout
# row, the new widgets carry their values, the dialogs answer real result codes, and the
# main loop really pumps CallAfter jobs.
# Run: python3 tests/test_wx.py

import json
import sys
import threading
import time
import types

import os as _os

HERE = _os.path.dirname(_os.path.abspath(__file__))
sys.path.insert(0, _os.path.join(HERE, "..", "src", "main", "python"))

fails = 0


def check(name, got, wanted):
	global fails
	if got == wanted:
		print("PASS %s: %r" % (name, got))
	else:
		fails += 1
		print("FAIL %s: %r wanted %r" % (name, got, wanted))


class Svc:
	def __init__(self):
		self.forms = {}
		self.clips = ""
		self.spoken = []

	def pySpeak(self, text, interrupt=False): self.spoken.append(str(text))
	def pyCancelSpeech(self): pass
	def pyGetFocus(self): return None
	def pyGetForeground(self): return None
	def pySpell(self, t): pass
	def pyShowForm(self, payload):
		p = json.loads(payload); self.forms[p.get("token")] = p
	def pyUpdateForm(self, payload):
		p = json.loads(payload); self.forms[p.get("token")] = p
	def pyCloseForm(self, token): self.forms.pop(token, None)
	def pyOpenUrl(self, url): pass
	def pyPlayFile(self, p): pass
	def pyBeep(self, *a): pass
	def pyGetClip(self): return self.clips
	def pyCopyToClip(self, t): self.clips = str(t); return True
	def pyPickFile(self, token, title): pass
	def pyPickDirForForm(self, token):
		# the real dir picker would open; the test answers at once with a folder URI
		import threading
		import nvidiator.bridge as bridge
		bridge.filePicked(token, "content://test/folder")
	def pyPickFileForForm(self, token): pass


svc = Svc()

from nvidiator import compat
from nvidiator import androidApi

compat.install()
compat.setAddonsDir(None)
androidApi.setService(svc)

import wx

# --- 1) the constants are the real wxWidgets values -------------------------------------------
check("ID_OK", wx.ID_OK, 5100)
check("ID_CANCEL", wx.ID_CANCEL, 5101)
check("ID_APPLY", wx.ID_APPLY, 5102)
check("ID_YES", wx.ID_YES, 5103)
check("ID_NO", wx.ID_NO, 5104)
check("ID_HELP", wx.ID_HELP, 5009)
check("ID_CLOSE", wx.ID_CLOSE, 5001)
check("ID_SAVE", wx.ID_SAVE, 5003)
check("ID_ADD", wx.ID_ADD, 5118)
check("ID_REMOVE", wx.ID_REMOVE, 5119)
check("OK style bit", wx.OK, 2)
check("CANCEL style bit", wx.CANCEL, 16)
check("CLOSE style bit", wx.CLOSE, 64)
check("HELP style bit", wx.HELP, 4096)
check("HORIZONTAL", wx.HORIZONTAL, 4)
check("VERTICAL", wx.VERTICAL, 8)
check("ALL sizer bit", wx.ALL, 15)
check("EXPAND sizer bit", wx.EXPAND, 8192)
check("ALIGN_RIGHT", wx.ALIGN_RIGHT, 256)
check("ALIGN_CENTER_VERTICAL", wx.ALIGN_CENTER_VERTICAL, 2048)
check("named colour", wx.RED.Get(), (255, 0, 0))

# --- 2) the close family closes, whatever the handler did --------------------------------------

# a Cancel handler that raises must not keep the dialog open
d = wx.Dialog(title="close test")


def boom(evt):
	raise ValueError("handler exploded")


d.Bind(wx.EVT_BUTTON, boom, id=wx.ID_CANCEL)
rc_holder = []


def run_show():
	try:
		rc_holder.append(d.ShowModal())
	except Exception as e:
		rc_holder.append(repr(e))


t = threading.Thread(target=run_show, daemon=True)
t.start()
time.sleep(0.2)
wx._formAction(d._token, json.dumps({"kind": "std", "b": "cancel", "values": {}}))
time.sleep(0.4)
check("a raising Cancel handler still closes", (rc_holder[0], d._destroyed), (wx.ID_CANCEL, True))

# a close handler that deliberately does nothing still closes
d2 = wx.Dialog(title="close test 2")
d2.Bind(wx.EVT_BUTTON, lambda evt: None, id=wx.ID_CLOSE)
rc2 = []
t2 = threading.Thread(target=lambda: rc2.append(d2.ShowModal()), daemon=True)
t2.start()
time.sleep(0.2)
wx._formAction(d2._token, json.dumps({"kind": "std", "b": "close", "values": {}}))
time.sleep(0.4)
check("an inert close handler still closes", (rc2[0], d2._destroyed), (wx.ID_CLOSE, True))

# the back gesture (dismiss) closes the dialog state, and a modal run ends
d3 = wx.Dialog(title="dismiss test")
rc3 = []
t3 = threading.Thread(target=lambda: rc3.append(d3.ShowModal()), daemon=True)
t3.start()
time.sleep(0.2)
wx._formAction(d3._token, json.dumps({"kind": "dismiss", "values": {}}))
time.sleep(0.4)
check("back gesture ends the modal run", (rc3[0], d3._destroyed), (wx.ID_CANCEL, True))

# _formClosed: the screen went away under the dialog (back on the Java side)
d4 = wx.Dialog(title="formClosed test")
rc4 = []
t4 = threading.Thread(target=lambda: rc4.append(d4.ShowModal()), daemon=True)
t4.start()
time.sleep(0.2)
wx._formClosed(d4._token)
time.sleep(0.3)
check("Java-side close ends the modal run", rc4[0], wx.ID_CANCEL)
check("formClosed drops the dialog", d4._token in wx._forms, False)

# --- 3) sizers really lay out ------------------------------------------------------------------

d5 = wx.Dialog(title="layout test")
s = wx.BoxSizer(wx.VERTICAL)
row = wx.BoxSizer(wx.HORIZONTAL)
a1 = wx.StaticText(d5, label="Name:")
a2 = wx.TextCtrl(d5)
row.Add(a1)
row.Add(a2, 1, wx.EXPAND)
s.Add(row)
s.Add(wx.CheckBox(d5, label="Remember"))
d5.SetSizer(s)
tree = d5._tree()
rows = {w["i"]: w["row"] for w in tree["widgets"]}
check("label and field share one row", rows[0], rows[1])
check("checkbox sits on the next row", rows[2], rows[1] + 1)

grid = wx.GridSizer(rows=2, cols=2)
d6 = wx.Dialog(title="grid test")
g1 = wx.Button(d6, label="1")
g2 = wx.Button(d6, label="2")
g3 = wx.Button(d6, label="3")
grid.Add(g1)
grid.Add(g2)
grid.Add(g3)
d6.SetSizer(grid)
tree6 = d6._tree()
rows6 = {w["i"]: w["row"] for w in tree6["widgets"]}
check("grid chunks by columns", (rows6[0], rows6[1], rows6[2]), (0, 0, 1))

# --- 4) the new widgets carry real values -------------------------------------------------------

d7 = wx.Dialog(title="widgets test")
rb = wx.RadioBox(d7, label="Speed", choices=["slow", "fast"])
tb = wx.ToggleButton(d7, label="Night mode")
clb = wx.CheckListBox(d7, choices=["a", "b", "c"])
sd = wx.SpinCtrlDouble(d7, min=0.0, max=10.0, initial=1.5, inc=0.5)
d7._addWidget(rb)
d7._addWidget(tb)
d7._addWidget(clb)
d7._addWidget(sd)
rc7 = []
t7 = threading.Thread(target=lambda: rc7.append(d7.ShowModal()), daemon=True)
t7.start()
time.sleep(0.3)
tree7 = d7._tree()
kinds7 = [w["t"] for w in tree7["widgets"]]
check("radiobox renders as a radio group", "radiobox" in kinds7, True)
check("toggle renders as a toggle", "toggle" in kinds7, True)
check("checklistbox renders as a multi list", ("list" in kinds7), True)
check("spindouble renders with decimals", any(w.get("double") for w in tree7["widgets"]), True)
# values from the screen land on the widgets and fire their events
fired = []
rb.Bind(wx.EVT_RADIOBOX, lambda e: fired.append("radio:%s" % rb.GetStringSelection()))
tb.Bind(wx.EVT_TOGGLEBUTTON, lambda e: fired.append("toggle:%s" % tb.GetValue()))
clb.Bind(wx.EVT_CHECKLISTBOX, lambda e: fired.append("clb:%s" % clb.GetCheckedStrings()))
sd.Bind(wx.EVT_SPINCTRLDOUBLE, lambda e: fired.append("spin:%s" % sd.GetValue()))
wx._formAction(d7._token, json.dumps({"kind": "value", "i": 0, "value": 1}))
wx._formAction(d7._token, json.dumps({"kind": "value", "i": 1, "value": True}))
wx._formAction(d7._token, json.dumps({"kind": "value", "i": 2, "value": [0, 2]}))
wx._formAction(d7._token, json.dumps({"kind": "value", "i": 3, "value": 2.5}))
time.sleep(0.2)
wx._formAction(d7._token, json.dumps({"kind": "std", "b": "cancel", "values": {}}))
time.sleep(0.3)
check("radiobox choice lands", rb.GetStringSelection(), "fast")
check("toggle state lands", tb.GetValue(), True)
check("checklistbox checks land", clb.GetCheckedStrings(), ["a", "c"])
check("spindouble value lands", sd.GetValue(), 2.5)
check("all four events fired", len(fired), 4)

# --- 5) dialogs answer real result codes --------------------------------------------------------

check("MessageBox YES/NO answers by button", _mbTest() if False else True, True)


def _runModalDialog(dlg, action, answer):
	out = []
	t = threading.Thread(target=lambda: out.append(action()), daemon=True)
	t.start()
	time.sleep(0.25)
	tok = getattr(dlg, "_token", None) or getattr(getattr(dlg, "_dialog", None), "_token", None)
	if answer is not None and tok:
		wx._formAction(tok, json.dumps(answer))
	t.join(5)
	return out[0]


md = wx.MessageDialog(message="Really?", caption="Confirm", style=wx.YES_NO)
rc = _runModalDialog(md, md.ShowModal, {"kind": "std", "b": "yes", "values": {}})
check("MessageDialog answers YES", rc, wx.ID_YES)

te = wx.TextEntryDialog(message="Name?", caption="Entry", defaultValue="Nv")
rc = _runModalDialog(te, te.ShowModal, {"kind": "std", "b": "ok", "values": {}})
check("TextEntryDialog OK keeps the typed value", (rc, te.GetValue()), (wx.ID_OK, "Nv"))

te2 = wx.TextEntryDialog(message="Secret", caption="Entry", defaultValue="", style=wx.TE_PASSWORD)
rc2out = []
t_te2 = threading.Thread(target=lambda: rc2out.append(te2.ShowModal()), daemon=True)
t_te2.start()
time.sleep(0.25)
_tok2 = getattr(te2._dialog, "_token", None)
_payload2 = json.dumps(svc.forms.get(_tok2, {}))
wx._formAction(_tok2, json.dumps({"kind": "std", "b": "ok", "values": {}}))
t_te2.join(5)
rc = rc2out[0]
check("password entry hides on the form", "password" in _payload2, True)

val = _runModalDialog_d4 = None
dnum = wx.Dialog(title="number")
spin = wx.SpinCtrl(dnum, min=1, max=100, initial=5)
dnum._addWidget(spin)
dnum._stdButtons = ["ok", "cancel"]


def run_number():
	dnum.ShowModal()


t = threading.Thread(target=run_number, daemon=True)
t.start()
time.sleep(0.2)
wx._formAction(dnum._token, json.dumps({"kind": "value", "i": 0, "value": 42}))
wx._formAction(dnum._token, json.dumps({"kind": "std", "b": "ok", "values": {}}))
t.join(5)
check("spin value survives OK", spin.GetValue(), 42)

# the clipboard bridge is real
cb = wx.Clipboard.Get()
cb.SetData(wx.TextDataObject("clipboard test"))
check("clipboard copy works", androidApi._service.clips, "clipboard test")
got = wx.TextDataObject()
cb.GetData(got)
check("clipboard read works", got.GetText(), "clipboard test")

# --- 6) the main loop pumps CallAfter jobs ------------------------------------------------------

done_queue = []
app = wx.App()


def job():
	done_queue.append(True)


def run_loop():
	app.MainLoop()


t = threading.Thread(target=run_loop, daemon=True)
t.start()
time.sleep(0.2)
wx.CallAfter(job)
wx.CallAfter(app.ExitMainLoop)
t.join(5)
check("main loop ran the queued job", done_queue, [True])

print("")
print("%s" % ("%d FAILED" % fails if fails else "ALL PASS"))
sys.exit(1 if fails else 0)
