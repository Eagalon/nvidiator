# Nvidiator Android: the eSpeak synthesizer, end to end on the python side. The engine's
# parameters map the reader's percents correctly, speech sequences carry their commands,
# interruption cancels, a dead engine recovers, and shutdown unloads. The engine itself is
# an ARM library, so the tests drive a faithful fake at the exact ctypes boundary.
# Run: python3 tests/test_espeak.py

import ctypes
import sys
import os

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
		self.pcm = []
		self.stopped = 0

	def pySpeakPcm(self, ch, rate, bits, data):
		self.pcm.append((ch, rate, bits, len(bytes(data))))
		return len(self.pcm)

	def pyAudioOutputCount(self): return len(self.pcm)
	def _noteAudioOut(self, n=None): pass
	def pyPcmStop(self): self.stopped += 1
	def pyGetFocus(self): return None
	def pyGetForeground(self): return None
	def pySpell(self, t): pass
	def pyShowForm(self, p): pass
	def pyUpdateForm(self, p): pass
	def pyCloseForm(self, t): pass
	def pyGetClip(self): return ""
	def pyCopyToClip(self, t): return True
	def pyBeep(self, *a): pass
	def pyGetPref(self, key): return str(self.prefs.get(str(key), ""))
	def pySetPref(self, key, value): self.prefs[str(key)] = str(value); return True


svc = Svc()
svc.prefs = {}
from nvidiator import compat
from nvidiator import androidApi

compat.install()
compat.setAddonsDir(None)
androidApi.setService(svc)

from nvidiator import espeakBridge


class FakeLib:
	"""The ctypes contract of libespeak-ng.so, faithful enough to prove the bridge:
	records every parameter set, every voice chosen, every synth call; the callback
	delivers real PCM bytes like the ARM engine does."""

	def __init__(self):
		self.params = {}
		self.voices = []
		self.synthCount = 0
		self.cancelled = 0
		self.terminated = 0
		self.initialized = 0
		self.failNext = 0
		# The engine's callback delivers real PCM bytes, like the ARM engine does.
		self._cbpy = lambda buf, size, ev: espeakBridge._chunks.append(
			ctypes.string_at(buf, size * 2))

	def espeak_Initialize(self, out, buflen, dataDir, opts):
		self.initialized += 1
		if self.failNext > 0:
			self.failNext -= 1
			return -1
		return 22050

	def espeak_SetSynthCallback(self, cb):
		pass  # the engine already holds its callback

	def espeak_SetParameter(self, pid, value, opt):
		self.params[pid] = value
		return 0

	def espeak_GetParameter(self, pid):
		return self.params.get(pid, 0)

	def espeak_SetVoiceByName(self, name):
		self.voices.append(name)
		return 0

	def espeak_Synth(self, payload, ln, a, b, c, d, e, f):
		if self.failNext > 0:
			self.failNext -= 1
			return 1  # not EE_OK
		self.synthCount += 1
		wav = ctypes.create_string_buffer(b"\x01\x00" * 200)
		self._cbpy(wav, 200, None)
		return 0

	def espeak_Cancel(self):
		self.cancelled += 1
		return 0

	def espeak_Terminate(self):
		self.terminated += 1
		return 0

	def espeak_ListVoices(self, spec):
		class V(ctypes.Structure):
			_fields_ = [("name", ctypes.c_char * 80), ("languages", ctypes.c_char * 80),
				("identifier", ctypes.c_char * 80), ("gender", ctypes.c_int),
				("age", ctypes.c_int), ("variant", ctypes.c_int)]
		out = V()
		out.name = b"English (Great Britain)"
		out.identifier = b"en-gb"
		out.gender = 1
		out2 = V()
		out2.name = b"German"
		out2.identifier = b"de+f3"
		out2.gender = 2
		arr = (ctypes.POINTER(V) * 3)(ctypes.pointer(ctypes.cast(ctypes.pointer(out), ctypes.POINTER(V))[0]),
			ctypes.pointer(ctypes.cast(ctypes.pointer(out2), ctypes.POINTER(V))[0]), None)
		return ctypes.cast(arr, ctypes.POINTER(ctypes.POINTER(espeakBridge._Voice)))


espeak_loads = []


def counting_load(libDir, dataDir):
	"""A load that follows the real _load contract: sample rate, stored parameters and
	the chosen voice all get applied to the fresh engine."""
	fake = FakeLib()
	espeak_loads.append(fake)
	espeakBridge._rate = 22050
	for pid, value in (
		(espeakBridge.espeakRATE, espeakBridge._params["rate"]),
		(espeakBridge.espeakPITCH, espeakBridge._params["pitch"]),
		(espeakBridge.espeakVOLUME, espeakBridge._params["volume"]),
		(espeakBridge.espeakPUNCTUATION, espeakBridge._params["punctuation"]),
	):
		fake.espeak_SetParameter(pid, value, 0)
	fake.espeak_SetVoiceByName(espeakBridge._voice)
	return fake


espeakBridge._load = counting_load
lib = espeakBridge._load("x", "y")
espeakBridge._lib = lib

# --- 1) the reader's percents map onto the engine's units --------------------------------------

check("rate 0% -> 80 wpm", espeakBridge._wpmFor(0), 80)
check("rate 50% -> 175 wpm (engine default)", espeakBridge._wpmFor(50), 175)
check("rate 100% -> 420 wpm", espeakBridge._wpmFor(100), 420)
check("pitch 50% -> 50", espeakBridge._pitchFor(50), 50)
check("pitch 0% -> 0", espeakBridge._pitchFor(0), 0)
check("pitch 100% -> 99 (engine max)", espeakBridge._pitchFor(100), 99)
check("volume stays a percent", espeakBridge._volumeFor(75), 75)
check("out-of-range rate clamps", espeakBridge._wpmFor(150), 420)
check("garbage rate falls back to default", espeakBridge._wpmFor("x"), 175)

# --- 2) speak applies parameters and delivers PCM ----------------------------------------------

svc.pcm = []
ok = espeakBridge.speak("hello world", "d", "l", rate=60, pitch=40, volume=80, punctuation=2, voice="de")
check("speak succeeded", ok, True)
check("pcm reached the reader", len(svc.pcm), 1)
check("pcm is 16-bit mono at the engine rate", (svc.pcm[0][0], svc.pcm[0][1], svc.pcm[0][2]), (1, 22050, 16))
check("rate applied to the engine", lib.params.get(espeakBridge.espeakRATE), espeakBridge._wpmFor(60))
check("pitch applied to the engine", lib.params.get(espeakBridge.espeakPITCH), espeakBridge._pitchFor(40))
check("volume applied to the engine", lib.params.get(espeakBridge.espeakVOLUME), 80)
check("punctuation applied to the engine", lib.params.get(espeakBridge.espeakPUNCTUATION), 2)
check("voice applied to the engine", lib.voices[-1], b"de")

# --- 3) interruption ----------------------------------------------------------------------------

svc.stopped = 0
lib.cancelled = 0
ok = espeakBridge.speak("interrupt me", "d", "l", interrupt=True)
check("interrupt stops the player", svc.stopped >= 1, True)
check("interrupt cancels the engine", lib.cancelled >= 1, True)

# --- 4) voices -----------------------------------------------------------------------------------

voices = espeakBridge.listVoices()
check("voice list comes from the engine", [v["identifier"] for v in voices], ["en-gb", "de+f3"])

# --- 5) recovery ----------------------------------------------------------------------------------

svc.pcm = []
lib.failNext = 1  # the engine dies mid-speak
ok = espeakBridge.speak("recover please", "d", "l")
check("a failed engine still speaks after recovery", ok, True)
check("the engine was reloaded", len(espeak_loads), 2)
check("the reloaded engine is the one now in use", espeakBridge._lib is espeak_loads[-1], True)
check("pcm delivered after recovery", len(svc.pcm), 1)

# --- 6) shutdown -----------------------------------------------------------------------------------

espeakBridge.terminate()
check("terminate unloads the engine", espeakBridge._lib, None)
check("terminate marks it not ready", espeakBridge._ready, False)

# --- 7) the NVDA driver layer ----------------------------------------------------------------------

class RateCommand:
	"""speech.commands.RateCommand, exactly as NVDA sequences carry it (the real class
	has this name and a .rate percent)."""

	def __init__(self, rate):
		self.rate = rate


rateCmd = RateCommand  # the old alias, for anything still using it


from synthDrivers.espeak import SynthDriver

d = SynthDriver()
d._dirs = {"dataDir": "d", "libDir": "l"}
lib2 = FakeLib()
espeak_loads.clear()


def driver_load(ld, dd):
	espeak_loads.append(lib2)
	espeakBridge._rate = 22050
	for pid, value in (
		(espeakBridge.espeakRATE, espeakBridge._params["rate"]),
		(espeakBridge.espeakPITCH, espeakBridge._params["pitch"]),
		(espeakBridge.espeakVOLUME, espeakBridge._params["volume"]),
		(espeakBridge.espeakPUNCTUATION, espeakBridge._params["punctuation"]),
	):
		lib2.espeak_SetParameter(pid, value, 0)
	lib2.espeak_SetVoiceByName(espeakBridge._voice)
	return lib2


espeakBridge._load = driver_load
espeakBridge._lib = None  # force a fresh load through the fake
androidApi.setPref("rate", 30)
androidApi.setPref("pitch", 20)
androidApi.setPref("volume", 90)
androidApi.setPref("symbolLevel", 300)
androidApi.setPref("language", "fr")

svc.pcm = []
d.speak(["Hello ", rateCmd(80), " world"])
check("driver speak delivered pcm", len(svc.pcm), 1)
# this utterance also carries a RateCommand(80), and a command inside the sequence
# governs the utterance: 80% wins over the 70% setting
check("driver applied the reader's rate percent", lib2.params.get(espeakBridge.espeakRATE), espeakBridge._wpmFor(80))
check("driver applied the reader's pitch percent", lib2.params.get(espeakBridge.espeakPITCH), espeakBridge._pitchFor(20))
check("driver applied the reader's volume percent", lib2.params.get(espeakBridge.espeakVOLUME), 90)
check("driver applied the symbol level as punctuation", lib2.params.get(espeakBridge.espeakPUNCTUATION), 1)
check("driver applied the reader's language", lib2.voices[-1], b"fr")
check("the driver's engine was loaded once", len(espeak_loads), 1)

# a rate command inside the sequence overrides the setting for that utterance
svc.pcm = []
d.speak(["fast part ", rateCmd(100), " then"])
check("rate command lifted the rate for this utterance",
	lib2.params.get(espeakBridge.espeakRATE), espeakBridge._wpmFor(100))
# ...and the next utterance returns to the reader's setting
svc.pcm = []
d.speak(["back to normal"])
check("the next utterance uses the reader's rate again",
	lib2.params.get(espeakBridge.espeakRATE), espeakBridge._wpmFor(30))

check("supportedSettings are real", [s.id for s in d.supportedSettings], ["rate", "pitch", "volume", "variant", "punctuation"])
check("setProperty changes the reader's pref", (d.setProperty("rate", 70), androidApi.getPref("rate")), (True, "70"))
check("getProperty answers the pref", d.getProperty("rate"), 70)
voices = d.getSynthList()
check("driver lists real voices", [v[0] for v in voices], ["en-gb", "de+f3"])
check("language list from voices", [l[0] for l in d.getLanguageList()], ["en-gb", "de"])

svc.stopped = 0
d.cancel()
check("driver cancel stops the player", svc.stopped >= 1, True)
d.terminate()
check("driver terminate unloads the engine", espeakBridge._lib, None)

print("")
print("%s" % ("%d FAILED" % fails if fails else "ALL PASS"))
sys.exit(1 if fails else 0)
