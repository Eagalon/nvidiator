"""2.5: Emoticons speech replacement and No Beeps gesture/mode, with the real add-ons."""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import test_fleet as tf
fails = 0
def check(l, ok, extra=""):
    global fails
    fails += (not ok); print(("PASS " if ok else "FAIL ") + l + ("" if ok else "  " + str(extra)))
tf.fresh(); androidApi, screen = tf.setup(); androidApi.setService(screen)
import addonHandler, config, speech
from nvidiator import bridge
_mode={'v':'talk'}
screen.pySpeechMode=lambda: _mode['v']
screen.pySetPref=lambda k,v: _mode.__setitem__('v',v) or True
addonHandler.initialize(os.path.join(tf.HOME, "addons"))
T = os.environ.get("ADDON_TARGETS", "/tmp/targets")
for n in ("emoticons", "noBeeps"):
    addonHandler.installBundle(os.path.join(T, n + ".nvda-addon"))
addonHandler.restart()
print("failures", addonHandler._failures)
check("emoticons running", "emoticons" in addonHandler._running, addonHandler._failures)
check("noBeeps running", "noBeepsSpeechMode" in addonHandler._running, addonHandler._failures)
# turn the announcement on like the add-on's script does
import speechDictHandler
config.conf["emoticons"]["announcement"] = 1
plug = addonHandler._running["emoticons"][0]
import globalPlugins.emoticons as em
em.activateAnnouncement()
print("temp dict entries", len(speechDictHandler.dictionaries["temp"]))
out = bridge.filterSpeech("hello :) world")
print("OUT", repr(out))
check("smiley replaced", ":)" not in out and "smiley" in out.lower(), out)
# gesture: kb:NVDA+s
start = speech.getState()
r = addonHandler.executeGesture("kb:NVDA+s", "NVDA+s")
check("kb:NVDA+s handled by add-on", r)
seen = [int(speech.getState())]
for i in range(4):
    addonHandler.executeGesture("kb:NVDA+s", "NVDA+s"); seen.append(int(speech.getState()))
print("modes", seen)
check("no beeps mode appears", 1 not in seen, seen)
sys.exit(1 if fails else 0)
