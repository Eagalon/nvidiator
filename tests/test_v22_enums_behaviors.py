"""2.2: SpeechMode enum and NVDAObjects.behaviors. python3 tests/test_v22_enums_behaviors.py"""
import os, sys, json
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
import speech, enum
SM = speech.SpeechMode
check("SpeechMode is an IntEnum", issubclass(SM, enum.IntEnum))
check("speech.speech.SpeechMode is the same", speech.speech.SpeechMode is SM)
check("talk == 2 and off == 0", SM.talk == 2 and SM.off == 0 and SM.beeps == 1 and SM.onDemand == 3)
store = {}
screen.pySpeechMode = lambda: store.get("speechMode", "beeps")
st = speech.getState()
check("getState returns the current mode", st == SM.beeps and st == 1 and st.speechMode is SM.beeps, repr(st))
check("speech.speech.getState too", speech.speech.getState() == SM.beeps)
check("speech.speech.speechMode", speech.speech.speechMode is SM.beeps)
screen.pySetPref = lambda k, v: store.__setitem__(k, v) or True
speech.setSpeechMode(SM.off); check("set with enum", store["speechMode"] == "off")
speech.setSpeechMode(1); check("set with old number", store["speechMode"] == "beeps")
speech.speech.setSpeechMode("talk"); check("set with name", store["speechMode"] == "talk")
speech.setSpeechMode(SM.onDemand); check("on-demand is kept", speech.getState() == SM.onDemand)
speech.setSpeechMode(SM.talk)
check("old style compare in a dict/list", speech.getState() in (2,) and [SM.talk].index(2) == 0)
check("json of mode works", json.dumps(SM.talk) == "2")

from NVDAObjects import behaviors as b, NVDAObject
names = "Dialog EditableText EditableTextWithoutAutoSelectDetection EditableTextWithAutoSelectDetection EditableTextWithSuggestions ProgressBar Terminal LiveText RowWithFakeNavigation RowWithoutCellObjects FocusableUnfocusableContainer ToolTip Notification CandidateItem".split()
for n in names:
	c = getattr(b, n, None)
	check("behaviors." + n + " exists", isinstance(c, type) and issubclass(c, NVDAObject), c)
import controlTypes
class Kid(NVDAObject): pass
class D(b.Dialog): pass
d = D(role=controlTypes.Role.DIALOG, name="Delete?")
d.children = [Kid(role=controlTypes.Role.STATICTEXT, name="This cannot be undone."), Kid(role=controlTypes.Role.BUTTON, name="OK")]
d.children[1].isFocusable = True
d.children[0].isFocusable = False
check("Dialog description is its static text", d.description == "This cannot be undone.", d.description)
r = b.RowWithoutCellObjects(role=controlTypes.Role.TABLEROW)
r.children = [Kid(name="A"), Kid(name="B")]
check("RowWithoutCellObjects name joins cells", r.name == "A, B", r.name)
rf = b.RowWithFakeNavigation(); rf.children = [Kid(name="x"), Kid(name="y")]
rf.script_moveToNextColumn(); check("fake row nav speaks cell", "x" in screen.spoken[-1], screen.spoken[-2:])
pb = b.ProgressBar(role=controlTypes.Role.PROGRESSBAR, value="40%"); check("ProgressBar value", pb.progressValue == 40.0); pb.event_valueChange()
class L(b.LiveText):
	txt = "a\n"
	def _getText(self): return self.txt
l = L(); l.startMonitoring(); l.txt = "a\nnew line\n"; l.pollInterval = 0.05
import time; time.sleep(1.2); l.stopMonitoring()
check("LiveText speaks new lines", any("new line" in s for s in screen.spoken), screen.spoken[-3:])
t = b.Terminal(); check("Terminal is LiveText", isinstance(t, b.LiveText))
e = b.EditableTextWithoutAutoSelectDetection(); check("editable instantiates", e is not None)
import config; config.conf["presentation"]["reportTooltips"] = True
b.ToolTip(name="tip").event_show(); b.Notification(name="n").event_alert()
check("ToolTip speaks", "tip" in screen.spoken)
# an add-on that imports from behaviors loads
import types
src = "from NVDAObjects.behaviors import Dialog, EditableText, ProgressBar, Terminal, LiveText, RowWithFakeNavigation, ToolTip\nimport speech\nOK = speech.getState() == speech.SpeechMode.talk\n"
m = types.ModuleType("fakeaddon"); exec(src, m.__dict__); check("add-on style import loads", m.OK)
print("FAILS", fails)
sys.exit(1 if fails else 0)
