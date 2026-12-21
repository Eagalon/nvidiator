import os, sys, traceback
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import test_fleet as tf
tf.fresh(); androidApi, screen = tf.setup(); androidApi.setService(screen)
import addonHandler, config, speech
from nvidiator import bridge
screen.pyBeep=lambda *a: None
_clip=[]
screen.pyCopyToClip=lambda t: _clip.append(t) or True
addonHandler.initialize(os.path.join(tf.HOME, "addons"))
addonHandler.installBundle(os.path.join(os.environ.get("ADDON_TARGETS","/tmp/targets"), "speechHistory.nvda-addon"))
print(addonHandler.restart(), addonHandler._failures)
fails=0
def step(label, fn):
    global fails
    try: fn(); print("PASS", label)
    except BaseException:
        fails+=1; print("FAIL", label); traceback.print_exc()
import globalPlugins.speechHistory as sh
plug = addonHandler._running["speechHistory"][0]
def speak():
    speech.speech.speak(["hello", "world"])
    speech.speech.speak(["second thing"], symbolLevel=None, priority=None)
    import queueHandler; 
    for _ in range(3):
        try: queueHandler.flush() if hasattr(queueHandler,"flush") else None
        except Exception: pass
step("speak twice with kwargs", speak)
def hist():
    import queueHandler
    print("history", list(plug._history))
step("history", hist)
def show(): plug.script_showHistory(None)
step("show history", show)
def prev():
    plug._history.appendleft(["a"]); plug._history.appendleft(["b"]); plug.history_pos=0
    plug.script_prevString(None); plug.script_nextString(None); plug.script_copyLast(None)
step("review+copy", prev)
step("record", lambda:(plug.script_startRecording(None), plug.script_stopRecording(None)))
def panel():
    import gui
    p = sh.SpeechHistorySettingsPanel(None)
    p.makeSettings(__import__("wx").BoxSizer(__import__("wx").VERTICAL)) if False else None
    return p
import json
def panelOpen():
    from nvidiator import bridge
    panels = json.loads(bridge.addonSettingsPanels())
    p = [x for x in panels if "history" in x["title"].lower()][0]
    r = json.loads(bridge.showAddonSettingsPanel(p["id"])); print(r)
    assert r.get("ok"), r
step("panel opens", panelOpen)
print("clip", _clip)
# stored values that came back as text (old saved files) must still be numbers
config.conf['speechHistory']['maxHistoryLength'] = '300'
config.conf['speechHistory']['beepFrequency'] = ''
v=config.conf['speechHistory']['maxHistoryLength']; b=config.conf['speechHistory']['beepFrequency']
print('types', repr(v), repr(b))
from collections import deque
step('deque from config text', lambda: deque(maxlen=config.conf['speechHistory']['maxHistoryLength']))
step('beep from config empty', lambda: __import__('tones').beep(config.conf['speechHistory']['beepFrequency'], config.conf['speechHistory']['beepDuration']))
sys.exit(1 if fails else 0)

