"""2.7: the REAL Advanced Audio Themes add-on: loads, settings panel opens and saves,
3D sounds (angles) reach the phone player as stereo PCM with the right side louder."""
import os, sys, time, json, array, traceback, threading
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import test_fleet as tf
tf.fresh(); androidApi, screen = tf.setup()
# a recording phone: every PCM player call is kept
class Rec:
    def __init__(s): s.opened=[]; s.writes=[]; s.vols={}; s.closed=[]; s.n=100
    def pyPcmOpen(s, ch, rate): s.n+=1; s.opened.append((s.n,ch,rate)); return s.n
    def pyPcmWrite(s,h,data): s.writes.append((h,bytes(data)))
    def pyPcmStopH(s,h): pass
    def pyPcmPauseH(s,h,p): pass
    def pyPcmVolume(s,h,l,r): s.vols[h]=(l,r)
    def pyPcmPitch(s,h,r): pass
    def pyPcmCloseH(s,h): s.closed.append(h)
    def pyBeep(s,*a): pass
rec=Rec()
for k in dir(rec):
    if k.startswith("py"): setattr(screen,k,getattr(rec,k))
androidApi.setService(screen)
import addonHandler, config
addonHandler.initialize(os.path.join(tf.HOME, "addons"))
addonHandler.installBundle(os.path.join(os.environ.get("ADDON_TARGETS","/tmp/targets"), "audioThemes.nvda-addon"))
print("restart failures:", addonHandler.restart(), addonHandler._failures)
fails=0
def step(label, fn):
    global fails
    try: fn(); print("PASS", label)
    except BaseException:
        fails+=1; print("FAIL", label); traceback.print_exc()
plug = addonHandler._running["advanced_audio_themes"][0]
h = plug.handler
def loaded():
    assert h.active_theme is not None, "no theme"
    assert h.player is not None and h.player.steam_audio_active, "steam stand-in not active"
step("add-on loads, theme active, 3D engine initialised", loaded)
def lr_energy(data):
    a=array.array("h"); a.frombytes(data[:len(data)-len(data)%4])
    L=sum(abs(x) for x in a[0::2]); R=sum(abs(x) for x in a[1::2]); return L,R
def waitwrites(n, t=8):
    end=time.time()+t
    while time.time()<end and len(rec.writes)<n: time.sleep(0.05)
wav=[os.path.join(h.active_theme.directory if hasattr(h.active_theme,'directory') else '', 'button.wav')]
import glob
f=glob.glob(os.path.join(tf.HOME,"addons","advanced_audio_themes","globalPlugins","audiothemes","Themes","Default","button.wav"))[0]
def play3d(angle):
    rec.writes.clear(); h.player.audio3d=True
    h.player.play_file(f, audio3d=True, angle_x=angle, angle_y=0)
    waitwrites(1); assert rec.writes, "no PCM reached the player"
    return lr_energy(rec.writes[-1][1]), len(rec.writes[-1][1])
res={}
def right():
    (L,R),n=play3d(70); res['r']=(L,R); print("angle +70 L,R",L,R,"bytes",n); assert R>L*1.5 and n>1000
step("sound at +70 degrees: PCM reaches player, right louder", right)
def left():
    (L,R),n=play3d(-70); res['l']=(L,R); print("angle -70 L,R",L,R); assert L>R*1.5
step("sound at -70 degrees: left louder", left)
def centre():
    (L,R),n=play3d(0); print("angle 0",L,R)
step("centre sound plays", centre)
def revb():
    from nvidiator import steamAudioAndroid as sa
    rec.writes.clear()
    h.player.steam_audio.set_reverb_settings(0.8,0.3,0.6,0.5,1.0)
    cfg=h.player._cached_config
    cfg["UnspokenReverb"]=True
    h.player.play_file(f, audio3d=True, angle_x=30, angle_y=10)
    waitwrites(1); print("last steam call", sa.lastCall); assert rec.writes
    assert sa.lastCall.get("kind")=="reverb" and sa.lastCall["outBytes"]>sa.lastCall["inBytes"]
    cfg["UnspokenReverb"]=False
step("reverb makes the sound longer (tail) and plays", revb)
def themesound():
    rec.writes.clear()
    h.play_theme_sound("button", angle_x=-40, angle_y=0); waitwrites(1); assert rec.writes, "theme sound did not reach player"
step("theme sound by name reaches the player", themesound)
def playersOpen():
    assert rec.opened and all(c in (1,2) for _,c,_ in rec.opened), rec.opened
    print("players opened", len(rec.opened), set((c,r) for _,c,r in rec.opened))
step("players opened as 16-bit AudioTracks", playersOpen)
# settings panel
def panel():
    from nvidiator import bridge
    panels=json.loads(bridge.addonSettingsPanels()); print([p["title"] for p in panels])
    p=[x for x in panels if "audio" in x["title"].lower()][0]
    r=json.loads(bridge.showAddonSettingsPanel(p["id"])); print(r); assert r.get("ok"), r
step("settings panel opens in the app", panel)
def panelSave():
    import wx
    forms=[]
    screen.pyShowForm=lambda p: forms.append(json.loads(p)); screen.pyUpdateForm=lambda p: forms.append(json.loads(p))
    from nvidiator import bridge
    panels=json.loads(bridge.addonSettingsPanels()); p=[x for x in panels if "audio" in x["title"].lower()][0]
    bridge.showAddonSettingsPanel(p["id"]); form=forms[0]; host=wx._forms[form["token"]]; ws=form["widgets"]
    print(" widgets:", [(w.get("t"), (w.get("label") or w.get("name") or "")[:25]) for w in ws][:30])
    vals={str(i):w.get("value") for i,w in enumerate(ws)}
    for i,w in enumerate(ws):
        if w.get("t")=="slider": vals[str(i)]=35
        if w.get("t")=="check": vals[str(i)]=not w.get("value")
        if w.get("t")=="choice" and w.get("options"): vals[str(i)]=min(1,len(w["options"])-1)
    screen.spoken.clear(); host._onAction({"kind":"std","b":"ok","values":vals})
    print(" spoken after save:", screen.spoken[-3:])
    bad=[s for s in screen.spoken if "error" in s.lower() or "could not" in s.lower()]
    assert not bad, bad
    sec=config.conf["audiothemes"]; print(" saved:", dict(sec))
    assert "volume" in sec
step("settings panel: change controls, press OK, saved with no error", panelSave)
def after():
    h.player.audio3d=True; rec.writes.clear()
    h.player.play_file(f, audio3d=True, angle_x=50, angle_y=0); waitwrites(1); assert rec.writes
step("3D sound still plays after the settings were saved", after)
print("FAILS", fails)
sys.exit(1 if fails else 0)
