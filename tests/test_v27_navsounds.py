"""2.7: the REAL Navigation Sound Effects add-on. Reproduces the "sound type for navigation not
found" error with bad saved values, drives the settings panel like the app does (index values),
presses Save, and presses "import sound theme..." (file picker + theme-type dialog).
ADDON_TARGETS=/tmp/targets python3 tests/test_v27_navsounds.py"""
import faulthandler; faulthandler.dump_traceback_later(40, exit=True)
import json, os, sys, time, threading, zipfile, shutil, wave, struct, math, traceback
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import test_fleet as tf
tf.fresh(); androidApi, screen = tf.setup()
class Rec:
    def __init__(s): s.writes=[]; s.n=100
    def pyPcmOpen(s,ch,rate): s.n+=1; return s.n
    def pyPcmWrite(s,h,d): s.writes.append((h,bytes(d)))
    def pyPcmStopH(s,h): pass
    def pyPcmPauseH(s,h,p): pass
    def pyPcmVolume(s,h,l,r): pass
    def pyPcmPitch(s,h,r): pass
    def pyPcmCloseH(s,h): pass
rec=Rec()
for k in dir(rec):
    if k.startswith("pyPcm"): setattr(screen,k,getattr(rec,k))
androidApi.setService(screen)
import addonHandler, config, wx
from nvidiator import bridge
addonHandler.initialize(os.path.join(tf.HOME,"addons"))
addonHandler.installBundle(os.path.join(os.environ.get("ADDON_TARGETS","/tmp/targets"),"navSounds.nvda-addon"))
sp=os.path.join(tf.HOME,"addons",".settings.json")
# an old broken save: a NUMBER where the add-on wants a theme name
json.dump({"NavigationSounds":{"soundType":0,"type":0}}, open(sp,"w"))
print("restart failures:", addonHandler.restart(), addonHandler._failures)
fails=0
def step(label, fn):
    global fails
    try: fn(); print("PASS", label)
    except BaseException:
        fails+=1; print("FAIL", label); traceback.print_exc()
import globalPluginHandler
plug=[g for g in globalPluginHandler.runningPlugins if "NavigationSounds" in type(g).__module__][0]
step("add-on starts although the saved theme name was the number 0", lambda: plug.loc_nav_sounds.is_dir() or (_ for _ in ()).throw(AssertionError(plug.loc_nav_sounds)))
forms=[]
screen.pyShowForm=lambda p: forms.append(json.loads(p)); screen.pyUpdateForm=lambda p: forms.append(json.loads(p))
panels=json.loads(bridge.addonSettingsPanels())
p=[x for x in panels if "navigation" in x["title"].lower()][0]
r=json.loads(bridge.showAddonSettingsPanel(p["id"])); form=forms[0]; host=wx._forms[form["token"]]; ws=form["widgets"]
def panelSave():
    ch=[i for i,w in enumerate(ws) if w.get("t")=="choice"]
    names=[ws[i]["options"] for i in ch]; assert all(names), "a theme list is empty"
    for i in ch: host._onAction({"kind":"value","i":i,"value":2})
    vals={str(i):w.get("value") for i,w in enumerate(ws)}
    for i in ch: vals[str(i)]=2
    screen.spoken.clear()
    host._onAction({"kind":"std","b":"ok","values":vals})
    sec=config.conf["NavigationSounds"]
    print(" saved:", sec["soundType"], sec["type"], "spoken:", screen.spoken)
    assert sec["soundType"]==names[0][2] and sec["type"]==names[1][2]
    assert not [s for s in screen.spoken if "not found" in s.lower() or "could not save" in s.lower()]
step("Save with a changed 'select sound' choice: no error, names stored", panelSave)
def sounds_play():
    plug.audio_manager.clear_players() if hasattr(plug.audio_manager,'clear_players') else None
    plug.cache_sounds(); time.sleep(3)
    snd=sorted(plug.nav_sounds); assert snd, "no sounds loaded"
    rec.writes.clear(); plug.audio_manager.play(snd[0]); time.sleep(1.5)
    assert rec.writes and len(rec.writes[0][1])>100, "no PCM reached the player"
    print(" loaded", len(snd), "first", snd[0], "bytes", len(rec.writes[0][1]))
step("sounds of the chosen theme load and their PCM reaches the player", sounds_play)
# import sound theme... : file picker then the 'theme type' dialog
tmp="/tmp/v27theme"; shutil.rmtree(tmp,ignore_errors=True); os.makedirs(tmp)
def mkwav(path):
    with wave.open(path,"wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050)
        w.writeframes(b"".join(struct.pack("<h",int(12000*math.sin(i/8))) for i in range(4000)))
mkwav(tmp+"/button.wav"); mkwav(tmp+"/link.wav")
zp="/tmp/v27theme.zip"
with zipfile.ZipFile(zp,"w") as z:
    z.write(tmp+"/button.wav","MyTheme/button.wav"); z.write(tmp+"/link.wav","MyTheme/link.wav")
picked=[]
def fakePick(token,title=""):
    picked.append(title)
    threading.Timer(0.3, lambda: bridge.filePicked(token, zp)).start()
androidApi.pickFile=fakePick
importIdx=[i for i,w in enumerate(ws) if "import" in (w.get("label") or "").lower()][0]
def doImport():
    # the add-on then shows its 'theme type' dialog: answer OK from another thread
    before=len(forms)
    def answer():
        print(' forms now', [(getattr(d,'title',None), getattr(d,'_modalEvent',None)) for d in wx._forms.values()])
        end=time.time()+15
        while time.time()<end:
            for t,d in list(wx._forms.items()):
                ev=getattr(d,"_modalEvent",None)
                if d is not host and "theme type" in str(getattr(d,"title","")) and ev is not None and not ev.is_set() and not d._destroyed:
                    time.sleep(0.2)
                    try: d._onAction({"kind":"std","b":"ok","values":{}})
                    except BaseException: traceback.print_exc()
                    print(" answered dialog", getattr(d,'title',None), d._returnCode); return
            time.sleep(0.1)
    threading.Thread(target=answer,daemon=True).start()
    screen.spoken.clear()
    t0=time.time()
    host._onAction({"kind":"button","i":importIdx})
    print(" picker opened:", picked, "took %.1fs"%(time.time()-t0), "spoken:", screen.spoken[-3:])
    assert picked, "the picker never opened"
    assert any("imported" in s for s in screen.spoken), screen.spoken
step("'import sound theme...' opens the picker, returns the path, imports", doImport)
def watch():
    # a slow user in the picker must not look like a freeze: beats are sent while waiting
    import wx as _w
    beats=[]
    orig=androidApi.heartbeat; androidApi.heartbeat=lambda: beats.append(1)
    try:
        androidApi.pickFile=lambda tok,title="": threading.Timer(3.2, lambda: bridge.filePicked(tok,"/tmp/x.zip")).start()
        d=_w.FileDialog(None,"x"); rc=d.ShowModal()
    finally: androidApi.heartbeat=orig
    print(" beats while waiting 3.2s:", len(beats)); assert len(beats)>=2 and d.GetPath()=="/tmp/x.zip"
step("waiting in the picker sends still-working beats", watch)
print("FAILS", fails)
sys.exit(1 if fails else 0)
