"""2.2: the chosen eSpeak stays selected and speaks every phrase. Uses the real eSpeak engine of
this computer (not the ARM library). Run: python3 tests/test_v22_espeak.py"""
import os, sys, json, time, threading
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src", "main", "python"))
fails = 0
def check(n, ok, extra=""):
	global fails
	if not ok: fails += 1
	print(("PASS " if ok else "FAIL ") + n + ("" if ok else " " + str(extra)))

DATA = "/usr/lib/x86_64-linux-gnu"; LIB = "/tmp/el"
class Svc:
	def __init__(self): self.pcm = []; self.prefs = {}
	def espeakDirs(self): return json.dumps({"dataDir": DATA, "libDir": LIB})
	def pySpeakPcm(self, ch, rate, bits, data): self.pcm.append((rate, bits, len(bytes(data)))); time.sleep(0.05)
	def pyPcmStop(self): pass
	def pyGetPref(self, k): return str(self.prefs.get(str(k), ""))
	def pySetPref(self, k, v): self.prefs[str(k)] = str(v); return True
	def __getattr__(self, n): return lambda *a, **k: None
svc = Svc()
from nvidiator import compat, androidApi
compat.install(); compat.setAddonsDir(None); androidApi.setService(svc)
androidApi.espeakDirs = svc.espeakDirs

import synthDriverHandler as sdh
from nvidiator import bridge
ok = sdh.setSynth("espeak")
check("espeak is chosen (probe passes)", ok and sdh.getSynth() is not None, sdh.lastError())
n0 = len(svc.pcm)
for t in ["Hello", "Settings", "Navigation bar"]:
	r = bridge.synthSpeak(t)
	check("phrase %r spoken, no error" % t, r == "", r)
check("each phrase made its own audio", len(svc.pcm) - n0 == 3, len(svc.pcm) - n0)
check("still the chosen synth", sdh.getSynth() is not None and sdh.getSynth().name == "espeak")
# cancel while a phrase is made: dropped, not an error
res = []
th = threading.Thread(target=lambda: res.append(bridge.synthSpeak("a long phrase " * 30)))
th.start(); bridge.synthCancel(); th.join()
check("cancelled phrase is no error", res == [""], res)
check("speaks again after a cancel", bridge.synthSpeak("Back") == "")
# failure: reason is plain words
sdh.getSynth()._dirs = None
androidApi.espeakDirs = lambda: ""
r = bridge.synthSpeak("x")
check("failure gives a reason", bool(r), r)
print("FAILS", fails)
sys.exit(1 if fails else 0)
