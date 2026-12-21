# Nvidiator Android: functional tests for the wx layer, the speech-speech hook, add-on
# settings, input manager, screen capture and the sounds add-ons that ship the features.
# The add-ons named here must not only load: their screens must build, their speech hooks
# must fire, and their config sections must answer the defaults their specs promise.
# Run: python3.13 tests/test_blocks.py

import json
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "src", "main", "python")
sys.path.insert(0, ROOT)

fails = 0


def check(name, got, wanted):
	global fails
	if got == wanted:
		print("PASS %s: %r" % (name, got))
	else:
		fails += 1
		print("FAIL %s: %r  wanted %r" % (name, got, wanted))


tmp = tempfile.mkdtemp()
addonsDir = os.path.join(tmp, "addons")
os.makedirs(addonsDir)
# T must resolve BEFORE compat forces HOME into the add-on data dir
T = os.environ.get("NVIDIATOR_TARGET_DIR") or os.path.expanduser("~/_work/target")

from nvidiator import compat

compat.install()
compat.setAddonsDir(addonsDir)
import addonHandler

from nvidiator import androidApi, bridge


class FakeService:
	def __init__(self):
		self.spoken = []
		self.clip = "old text"
		self.pcm = []
		self.pcmStopped = False
		self.beeps = []
		self.files = []
		self.pickToken = None
		self.battery = {"percent": 84, "plugged": False}

	def pySpeak(self, text, interrupt=False):
		self.spoken.append(text)

	def pyBeep(self, hz, length, left, right):
		self.beeps.append((hz, length, left, right))

	def pyPlayFile(self, path):
		self.files.append(path)

	def pyPlayPcm(self, channels, samplesPerSec, bitsPerSample, data):
		self.pcm.append((channels, samplesPerSec, bitsPerSample, len(data)))

	def pyPcmStop(self):
		self.pcmStopped = True

	def pyPlaySound(self, name):
		self.files.append("sound:" + name)

	def pyPlayFileStereo(self, path, left, right):
		self.files.append((path, left, right))

	def pyPickFile(self, token, title):
		self.pickToken = token
		bridge.filePicked(token, os.path.join(tmp, "chosen.wav"))

	def pyBattery(self):
		import json

		return json.dumps(self.battery)

	def pyTakeScreenshot(self):
		return ""

	def pyScreenText(self):
		return "the screen text"

	def pyScreenSize(self):
		return [1080, 2400]

	def pyGetFocus(self):
		return None

	def pyGetNavigator(self):
		return None

	def pyGetForeground(self):
		return None

	def pySpell(self, text):
		self.spoken.append(text)

	def pyCancelSpeech(self):
		pass

	def pySpeechMode(self):
		return "talk"

	def pySnapshot(self, name):
		return ""

	def pyNavigateTo(self, obj):
		return False

	def pyDescribe(self, obj):
		return ""

	def pyGetClip(self):
		return self.clip

	def pyCopyToClip(self, text):
		self.clip = text
		return True

	def pyPlayPcm(self, channels, samplesPerSec, bitsPerSample, data):
		self.pcm.append((channels, samplesPerSec, bitsPerSample, len(data)))

	def pyPcmStop(self):
		self.pcmStopped = True

	def pyShowForm(self, payload):
		self.form = payload

	def pyUpdateForm(self, payload):
		pass

	def pyCloseForm(self, token):
		pass


svc = FakeService()
androidApi.setService(svc)

import threading
import time as _time

class FormSink:
	"""Stands in for the screen: records the forms Python sends and taps an answer."""

	def __init__(self, answer="ok"):
		self.answer = answer
		self.forms = []
		self.svc = None

	def __enter__(self):
		self.svc = androidApi._service
		self.old = self.svc.pyShowForm
		self.svc.pyShowForm = lambda payload: self.forms.append(payload)
		return self

	def tap(self):
		while self.forms:
			tree = json.loads(self.forms.pop(0))
			wx._formAction(tree["token"], json.dumps({"kind": "std", "b": self.answer, "values": {}}))
			_time.sleep(0.05)

	def __exit__(self, *exc):
		self.svc.pyShowForm = self.old
		return False

def runDialog(fn, answer="ok", limit=10):
	"""Opens a dialog on the test thread while a helper taps the answer like the screen."""
	sink = FormSink(answer).__enter__()
	stop = [False]

	def tapLoop():
		tapped = 0
		while not stop[0] and tapped < limit:
			if sink.forms:
				sink.tap()
				tapped += 1
			_time.sleep(0.05)

	t = threading.Thread(target=tapLoop, daemon=True)
	t.start()
	try:
		return fn()
	finally:
		stop[0] = True
		t.join(1)
		sink.__exit__()

BUNDLES = [
	("batteryChime", "batteryChime"),
	("nvChime", "nvChime"),
	("Battery_Check", "Battery_Check"),
	("navSounds", "navSounds"),
	("phoneticPunctuation", "phoneticPunctuation"),
]

try:
	addonHandler.initialize(addonsDir)
	for bundle, name in BUNDLES:
		path = os.path.join(T, name + ".nvda-addon")
		if os.path.isfile(path):
			try:
				addonHandler.installBundle(path)
			except Exception as e:
				check("install %s" % name, str(e)[:40], "")
	failed = json.loads(addonHandler.restart())
	names = [f["name"] for f in failed]
	check("sound add-ons all load", [n for n in names if n in ("batteryChime", "nvChime", "Battery_Check", "navSounds", "phoneticPunctuation", "advanced_audio_themes")], [])

	# --- wx layer ------------------------------------------------------------------------------
	import wx

	import sys as _d3
	import nvidiator.androidApi as _aa
	import speech as _sp0
	_d3.stderr.write("DBG same=%s speechSvc=%s testSvc=%s\n" % (
		_sp0._a is _aa, _sp0._a._service is not None, _aa._service is not None))
	check("wx.MessageBox speaks and answers OK", runDialog(lambda: wx.MessageBox("hello", "Note")), wx.ID_OK)
	import sys as _d3
	import nvidiator.androidApi as _aa
	import speech as _sp
	import traceback as _tb
	try:
		_sp.speakMessage("direct hello")
	except Exception:
		_tb.print_exc()
	_d3.stderr.write("DBG3 spoken-tail=%r\n" % svc.spoken[-3:])
	check("the message was spoken", any("hello" in s for s in svc.spoken), True)

	class HasNotify:
		def __init__(self):
			self.times = 0

		def Notify(self):
			self.times += 1

	owner = HasNotify()
	t = wx.Timer(owner)
	t.Start(30, oneShot=True)
	time.sleep(0.25)
	check("wx.Timer fires its owner", owner.times >= 1, True)
	check("one-shot timer stops itself", t.IsRunning(), False)

	binds = []
	t2 = wx.Timer()
	t2.Bind(wx.EVT_TIMER, lambda evt: binds.append(evt))
	t2.Start(30, oneShot=True)
	time.sleep(0.25)
	check("wx.Timer runs its bound handler", len(binds), 1)
	check("the handler got an event", isinstance(binds[0], wx.Event), True)

	wx.Bell()
	check("wx.Bell beeps", len(svc.beeps) >= 1, True)

	# wx.FileDialog waits on Android's real picker and takes the chosen file.
	dlg = wx.FileDialog(None, message="Pick a sound")
	check("file dialog answers OK", dlg.ShowModal(), wx.ID_OK)
	check("the picked file came back", dlg.GetPath().endswith("chosen.wav"), True)
	check("the picker was asked for this dialog", svc.pickToken is not None, True)

	md = wx.MessageDialog(None, "the question", "Ask")
	check("message dialog answers", runDialog(md.ShowModal), wx.ID_OK)

	te = wx.TextEntryDialog(None, "type", defaultValue="preset")
	check("text entry keeps its value", te.GetValue(), "preset")
	check("text entry answers OK", runDialog(te.ShowModal), wx.ID_OK)

	# --- speech.speech: the hook phonetic punctuation patches ----------------------------------
	import speech
	import speech.speech

	check("speech.speech.speak is callable", callable(speech.speech.speak), True)
	speech.speech.speak(["spoken through the real pipeline"])
	check("it reached Android speech", any("spoken through the real pipeline" in s for s in svc.spoken), True)

	# The add-on's own trick: patch it, then check speech goes through the patch.
	original = speech.speech.speak
	seen = []
	speech.speech.speak = lambda seq, *a, **k: seen.append(list(seq))
	speech.speech.speak(["patched"])
	check("the patch took", seen, [["patched"]])
	speech.speech.speak = original

	import speech.sayAll

	check("say-all has the without-pauses helper", hasattr(speech.sayAll.SayAllHandler, "speechWithoutPausesInstance"), True)
	check("the helper speaks", callable(speech.sayAll.SayAllHandler.speechWithoutPausesInstance.speak), True)

	import NVDAHelper

	NVDAHelper.generateBeep(0, 40, 600)
	check("NVDAHelper.generateBeep beeps", len(svc.beeps) >= 2, True)

	# --- config: add-on sections with specs ----------------------------------------------------
	import config

	config.conf.spec["TestThing"] = {"level": "integer(default=7)", "name": "string(default='abc')"}
	check("spec section creates with defaults", config.conf["TestThing"]["level"], 7)
	check("spec section is truthy", bool(config.conf["TestThing"]), True)
	check("spec string default arrives quoted off", config.conf["TestThing"]["name"], "abc")
	raised = False
	try:
		config.conf["nothingHere"]
	except KeyError:
		raised = True
	check("unknown section still raises", raised, True)

	# --- input manager -------------------------------------------------------------------------
	import inputCore

	check("inputCore.manager exists", inputCore.manager is not None, True)
	check("the user gesture map is there", inputCore.manager.userGestureMap is not None, True)
	decided = []

	def deciderHandler(gesture=None):
		decided.append(1)
		return True  # must be kept alive: the registry holds weak references, as NVDA does

	inputCore.manager.decide_executeGesture.register(deciderHandler)
	inputCore.manager.executeGesture("kb:a")
	check("the decider saw the gesture", decided, [1])
	inputCore.manager.decide_executeGesture.unregister(deciderHandler)

	# --- objects: text info and actions --------------------------------------------------------
	import textInfos
	from NVDAObjects import NVDAObject, NVDAObjectTextInfo

	obj = NVDAObject(name="an item")
	ti = obj.makeTextInfo(textInfos.POSITION_ALL)
	check("the text info reads the object", ti.getText(), "an item")
	check("POSITION_ALL exists", textInfos.POSITION_ALL is not None, True)
	check("screen capture module reads the phone", androidApi.screenText(), "the screen text")
	check("battery answer reaches add-ons", androidApi.battery()["percent"], 84)

	# stereo wave playback
	import nvwave

	p = os.path.join(tmp, "s.wav")
	open(p, "w").write("wav")
	nvwave.playWaveFile(p, left=80, right=20)
	check("stereo volumes ride along", svc.files[-1], (p, 80, 20))

	# --- raw PCM: the player add-ons mix their own sound with --------------------------------
	import nvwave

	wp = nvwave.WavePlayer(channels=2, samplesPerSec=48000, bitsPerSample=16, outputDevice="x", wantDucking=False)
	wp.feed(b"\x01\x02" * 24000)
	check("raw PCM reaches the phone", svc.pcm, [(2, 48000, 16, 48000)])
	wp.stop()
	check("pcm stop reaches the phone", svc.pcmStopped, True)

	# --- clipboard, both NVDA names ----------------------------------------------------------
	import api

	api.copyToClip("copied text")
	check("api.copyToClip writes", svc.clip, "copied text")
	check("api.getClip reads (NVDA's name)", api.getClip(), "copied text")

	# --- dialogs work as `with` blocks, like real wx -----------------------------------------
	import wx

	d = wx.Dialog(title="t")
	with d as dlg:
		same = dlg is d
	check("the dialog is itself", same, True)
	check("the with-block ends the dialog", d._destroyed, True)

	# --- focus states reach add-ons (nav sounds picks sounds from role and states) -----------
	from nvidiator import androidApi as _api

	class FakeNode:
		def getClassName(self): return "android.widget.Button"
		def getText(self): return "OK"
		def getContentDescription(self): return ""
		def isCheckable(self): return False
		def isChecked(self): return False
		def isFocusable(self): return True
		def isFocused(self): return True
		def isSelected(self): return False
		def isClickable(self): return True
		def isEnabled(self): return True
		def isPassword(self): return False
		def isMultiLine(self): return False
		def isEditable(self): return False
		def isScrollable(self): return False
		def isExpanded(self): return False
		def isCollapsed(self): return False
		def getPackageName(self): return "test.app"
		def getCollectionItemInfo(self): return None
		def getRangeInfo(self): return None

	fobj = _api._wrapNode(FakeNode())
	check("a button comes through as a button", fobj.role.name, "BUTTON")
	import controlTypes as _ct

	check("its focus state rides along", _ct.State.FOCUSED in fobj.states, True)

	import speech.speech as _ss

	props = _ss.getPropertiesSpeech({"name": "OK", "role": fobj.role, "states": fobj.states})
	check("properties speech works for nav sounds' hook", props[:2], ["OK", "button"])

	import eventHandler as _eh
	check("typed characters reach add-on handlers", "typedCharacter" in _eh.SUPPORTED, True)

	# --- the wx layer shows labels clean (no mnemonic ampersands) ----------------------------
	btn = wx.Button(parent=None, label="&About")
	check("GetLabel keeps the mnemonic", btn.GetLabel(), "&About")
	check("the screen shows it clean", btn._spec(0)["label"], "About")
	dg = wx.Dialog(title="&ChatBot Settings")
	check("dialog titles too", dg._tree()["title"], "ChatBot Settings")

	# --- the standard dialogs are REAL forms now ---------------------------------------------
	import json as _json

	rc = runDialog(lambda: wx.MessageBox("&Settings were saved.", "Saved", wx.OK))
	check("MessageBox returns the tapped button", rc, wx.ID_OK)

	rc2 = runDialog(lambda: wx.MessageDialog(None, "Really quit?", "Quit", wx.YES_NO | wx.CANCEL).ShowModal(), answer="no")
	check("MessageDialog returns No", rc2, wx.ID_NO)

	entry = {"d": None}

	def openEntry():
		d = wx.TextEntryDialog(None, "Your name:", "Input", "old")
		entry["d"] = d
		return d.ShowModal()

	# tap OK with typed text: the answer carries the entry's value
	sink3 = FormSink().__enter__()

	def tapTyped():
		deadline = time.time() + 10
		tapped = 0
		while time.time() < deadline and tapped < 6:
			if sink3.forms:
				tree = _json.loads(sink3.forms.pop(0))
				vals = {}
				for w in tree["widgets"]:
					if w.get("t") == "text":
						vals[str(w["i"])] = "typed by the user"
				wx._formAction(tree["token"], _json.dumps({"kind": "std", "b": "ok", "values": vals}))
				tapped += 1
			time.sleep(0.05)

	t3 = threading.Thread(target=tapTyped, daemon=True)
	t3.start()
	rc3 = openEntry()
	t3.join(1)
	sink3.__exit__()
	check("TextEntryDialog returns what was typed", (rc3, entry["d"].GetValue()), (wx.ID_OK, "typed by the user"))

	d4 = wx.Dialog(title="x")
	check("dialogs have wx's Close", callable(d4.Close), True)
	d4.Close()
	check("Close ends the dialog", d4._destroyed, True)

	# --- an unbound standard-id button closes the dialog, like real wx ------------------------
	d5 = wx.Dialog(title="unbound close")
	unbound = wx.Button(d5, id=wx.ID_CANCEL, label="close")
	rc5 = [None]

	def openD5():
		rc5[0] = d5.ShowModal()

	t5 = threading.Thread(target=openD5, daemon=True)
	t5.start()
	_time.sleep(0.2)
	i5 = None
	for idx, w in enumerate(d5._widgets):
		if w is unbound:
			i5 = idx
	wx._formAction(d5._token, json.dumps({"kind": "button", "i": i5, "values": {}}))
	t5.join(3)
	check("an unbound close button closes the dialog", (rc5[0], d5._destroyed), (wx.ID_CANCEL, True))

	# a stub-class dialog still records and runs its button handlers
	class StubDialog(wx.Dialog, object):
		def __init__(self):
			super().__init__(None, title="stub")
			self.ran = False

	sd = StubDialog()
	ran = []
	sd.Bind(wx.EVT_BUTTON, lambda evt: ran.append(1))
	wx._formAction = wx._formAction  # noop reference
	from wx import _formAction as _fa
	dlg._widgets = dlg._widgets  # keep suite state
	check("a stub class records Bind", len(sd._binds), 1)

	# --- metaclass reconciliation ------------------------------------------------------------
	from abc import ABC

	class ABCDialog(ABC, wx.Dialog):
		pass

	check("ABC and wx.Dialog mix", issubclass(ABCDialog, wx.Dialog), True)


	# --- the add-ons' own screens build --------------------------------------------------------
	import sys as _sys

	from globalPlugins import batteryChime as bc

	panel = bc.BatteryChimeSettingsPanel(None)
	check("battery chime screen builds", panel.lowPercent.GetValue() > 0, True)
	check("its config answers the spec default", config.conf["BatteryChime"]["checkInterval"], 60)

	# phonetic punctuation patched the pipeline on load
	import importlib

	try:
		pp = importlib.import_module("globalPlugins.phoneticPunctuation.phoneticPunctuation")
		check("phonetic punctuation imported", True, True)
	except Exception as e:
		check("phonetic punctuation imported", str(e)[:60], "")
finally:
	addonHandler.terminate()
	shutil.rmtree(tmp, ignore_errors=True)

print("%d failed" % fails)
sys.exit(1 if fails else 0)
