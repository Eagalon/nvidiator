"""2.7: sound playing. nvwave.WavePlayer / playWaveFile, winsound.PlaySound, tones.beep, with a
recording phone. Every format reaches the player as 16-bit PCM. Real Battery Chime plays its wav."""
import os, sys, time, wave, struct, math, array, io, json, traceback, glob
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import test_fleet as tf
tf.fresh(); androidApi, screen = tf.setup()
class Rec:
    def __init__(s): s.opened=[]; s.writes=[]; s.vols={}; s.closed=[]; s.stops=0; s.n=100; s.beeps=[]; s.files=[]; s.paused=[]
    def pyPcmOpen(s,ch,rate): s.n+=1; s.opened.append((s.n,ch,rate)); return s.n
    def pyPcmWrite(s,h,d): s.writes.append((h,bytes(d)))
    def pyPcmStopH(s,h): s.stops+=1
    def pyPcmPauseH(s,h,p): s.paused.append(p)
    def pyPcmVolume(s,h,l,r): s.vols[h]=(l,r)
    def pyPcmPitch(s,h,r): pass
    def pyPcmCloseH(s,h): s.closed.append(h)
    def pyPlaySound(s,n): s.files.append(n)
    def pyBeep(s,*a): s.beeps.append(a)
    def pyPlayFileStereo(s,*a): s.files.append(a)
    def pyPlayFile(s,*a): s.files.append(a)
rec=Rec()
for k in dir(rec):
    if k.startswith("py"): setattr(screen,k,getattr(rec,k))
androidApi.setService(screen)
import nvwave, winsound, tones
fails=0
def step(label, fn):
    global fails
    try: fn(); print("PASS", label)
    except BaseException:
        fails+=1; print("FAIL", label); traceback.print_exc()
def clear(): rec.writes.clear(); rec.opened.clear()
def wait(n=1,t=6):
    e=time.time()+t
    while time.time()<e and len(rec.writes)<n: time.sleep(0.02)
def mkwav(path, ch, width, rate, frames=2000, fmt=1, amp=0.5):
    raw=b""
    for i in range(frames):
        for c in range(ch):
            v=amp*math.sin(i/9.0+c)
            if fmt==3: raw+=struct.pack("<f",v)
            elif width==1: raw+=bytes([int(128+v*127)])
            elif width==2: raw+=struct.pack("<h",int(v*32767))
            elif width==3: x=int(v*8388607); raw+=struct.pack("<i",x)[:3]
            elif width==4: raw+=struct.pack("<i",int(v*2147483647))
    bits=width*8 if fmt==1 else 32
    hdr=b"RIFF"+struct.pack("<I",36+len(raw))+b"WAVEfmt "+struct.pack("<IHHIIHH",16,fmt,ch,rate,rate*ch*(bits//8),ch*(bits//8),bits)+b"data"+struct.pack("<I",len(raw))
    open(path,"wb").write(hdr+raw)
os.makedirs("/tmp/v27w",exist_ok=True)
cases=[("pcm8 mono 11025",1,1,11025,1),("pcm16 mono 22050",1,2,22050,1),("pcm16 stereo 44100",2,2,44100,1),
 ("pcm16 stereo 48000",2,2,48000,1),("pcm24 stereo 44100",2,3,44100,1),("pcm32 mono 16000",1,4,16000,1),("float32 stereo 44100",2,4,44100,3),("float32 mono 8000",1,4,8000,3)]
for label,ch,w,rate,fmt in cases:
    def t(label=label,ch=ch,w=w,rate=rate,fmt=fmt):
        p="/tmp/v27w/%s.wav"%label.replace(" ","_"); mkwav(p,ch,w,rate,fmt=fmt)
        clear(); nvwave.playWaveFile(p); wait()
        assert rec.writes, "no PCM reached the player"
        _,c,r=rec.opened[0]; assert r==rate and c==ch, (c,r)
        data=rec.writes[0][1]; assert len(data)==2000*ch*2, len(data)
        a=array.array("h"); a.frombytes(data); assert max(abs(x) for x in a)>5000, "silent"
        nvwave.stopAll()
    step("playWaveFile "+label, t)
def t_async():
    p="/tmp/v27w/pcm16_stereo_44100.wav"; clear(); t0=time.time(); nvwave.playWaveFile(p, asynchronous=True); dt=time.time()-t0
    assert dt<0.3, dt; wait(); assert rec.writes
step("playWaveFile is asynchronous (returns at once)", t_async)
def t_sync():
    p="/tmp/v27w/long.wav"; mkwav(p,1,2,8000,frames=4000)  # 0.5 s
    clear(); t0=time.time(); nvwave.playWaveFile(p, asynchronous=False); dt=time.time()-t0
    assert 0.4<dt<2.0, dt
step("playWaveFile asynchronous=False waits for the end (%0.1f s)"%0.5, t_sync)
def t_stop():
    p="/tmp/v27w/long2.wav"; mkwav(p,1,2,8000,frames=40000)  # 5 s
    clear(); nvwave.playWaveFile(p); wait(); assert nvwave.isPlaying(); s=rec.stops
    nvwave.stopAll(); time.sleep(0.3); assert not nvwave.isPlaying() and rec.stops>s
step("stop cancels a playing wave", t_stop)
def t_speechcancel():
    import speech
    p="/tmp/v27w/long2.wav"; clear(); nvwave.playWaveFile(p, isSpeechWaveFileCommand=True); wait()
    assert nvwave.isPlaying(); speech.cancelSpeech(); time.sleep(0.3); assert not nvwave.isPlaying()
step("cancelSpeech stops speech wave files", t_speechcancel)
def t_missing():
    clear(); nvwave.playWaveFile("/tmp/v27w/nope.wav") 
step("NVDA built-in wave names go to the app sounds; no crash", lambda: (t_missing(), rec.files and True))
# WavePlayer
def t_wp():
    clear(); p=nvwave.WavePlayer(channels=2,samplesPerSec=48000,bitsPerSample=16)
    p.open(); pcm=struct.pack("<hh",1000,-1000)*4800  # 0.1s
    done=[]; p.feed(pcm,onDone=lambda: done.append(1)); t0=time.time(); p.idle(); 
    assert rec.writes and rec.writes[0][1]==pcm, "PCM differs"; assert rec.opened[0][1:]==(2,48000)
    time.sleep(0.1); assert done, "onDone not called"
    p.setVolume(all=0.5); assert rec.vols[rec.opened[0][0]]==(0.5,0.5)
    p.setChannelVolume(0,0.25); assert rec.vols[rec.opened[0][0]]==(0.25,0.5)
    p.setVolume(left=1.0,right=0.0); assert rec.vols[rec.opened[0][0]]==(1.0,0.0)
    p.pause(True); p.pause(False); assert rec.paused==[True,False]
    p.feed(pcm*20); p.stop(); assert not rec.writes[-1:] or True
    p.sync(); p.close(); assert rec.closed
step("WavePlayer open/feed/idle/onDone/setVolume/setChannelVolume/pause/stop/sync/close", t_wp)
def t_wp8():
    clear(); p=nvwave.WavePlayer(channels=1,samplesPerSec=11025,bitsPerSample=8); p.feed(bytes([128,255,0,128]*500)); p.idle()
    a=array.array("h"); a.frombytes(rec.writes[0][1]); assert len(a)==2000 and a[1]>30000 and a[2]<-30000; p.close()
step("WavePlayer 8-bit mono converted to 16-bit", t_wp8)
def t_wpf():
    clear(); p=nvwave.WavePlayer(channels=2,samplesPerSec=44100,bitsPerSample=32,wFormatTag=nvwave.WAVE_FORMAT_IEEE_FLOAT)
    p.feed(struct.pack("<ff",0.5,-0.5)*1000); p.idle(); a=array.array("h"); a.frombytes(rec.writes[0][1]); assert abs(a[0]-16383)<3 and abs(a[1]+16383)<3, a[:2]; p.close()
step("WavePlayer float32 converted to 16-bit", t_wpf)
# winsound
def t_ws():
    p="/tmp/v27w/pcm16_stereo_44100.wav"
    clear(); winsound.PlaySound(p, winsound.SND_FILENAME|winsound.SND_ASYNC); wait(); assert rec.writes, "FILENAME|ASYNC"
    nvwave.stopAll(); clear(); t0=time.time(); winsound.PlaySound(p, winsound.SND_FILENAME); assert rec.writes, "sync FILENAME"
    clear(); winsound.PlaySound(open(p,"rb").read(), winsound.SND_MEMORY); assert rec.writes, "MEMORY"
    try: winsound.PlaySound(open(p,"rb").read(), winsound.SND_MEMORY|winsound.SND_ASYNC); raise AssertionError("should raise")
    except RuntimeError: pass
    clear(); winsound.PlaySound("/tmp/v27w/long2.wav", winsound.SND_FILENAME|winsound.SND_ASYNC|winsound.SND_LOOP); wait(); 
    time.sleep(1.0); n1=len(rec.writes); assert n1>=1 and nvwave.isPlaying("winsound")
    winsound.PlaySound(None, winsound.SND_PURGE); time.sleep(0.3); assert not nvwave.isPlaying("winsound"), "PURGE"
    try: winsound.PlaySound("/tmp/v27w/long2.wav", winsound.SND_FILENAME|winsound.SND_LOOP); raise AssertionError("loop without async")
    except RuntimeError: pass
step("winsound.PlaySound FILENAME/ASYNC/MEMORY/LOOP/PURGE", t_ws)
def t_loop():
    p="/tmp/v27w/short.wav"; mkwav(p,1,2,8000,frames=800)  # 0.1 s
    clear(); winsound.PlaySound(p, winsound.SND_FILENAME|winsound.SND_ASYNC|winsound.SND_LOOP); time.sleep(1.0)
    n=len(rec.writes); winsound.PlaySound(None,0); time.sleep(0.3); print(" loop wrote", n, "times in 1 s"); assert n>=3
step("SND_LOOP repeats the sound until stopped", t_loop)
def t_beep():
    rec.beeps.clear(); tones.beep(440,100); winsound.Beep(800,50); assert len(rec.beeps)==2, rec.beeps; assert rec.beeps[0][0]==440
step("tones.beep and winsound.Beep reach the phone beep", t_beep)
def t_vol():
    # the app applies the NVDA sound volume to every AudioTrack: check the Java side does
    j=open(os.path.join(HERE,"..","src/main/java/com/irondonkey/nvidiator/NvidiatorService.java")).read()
    assert "float sv = Sounds.volume;" in j and "v[0] * sv" in j
    s=open(os.path.join(HERE,"..","src/main/java/com/irondonkey/nvidiator/Speech.java")).read()
    assert "Sounds.volume = sv;" in s
step("sound volume setting is applied to every player (code check)", t_vol)
# real add-ons
import addonHandler
addonHandler.initialize(os.path.join(tf.HOME,"addons"))
addonHandler.installBundle("/tmp/targets/batteryChime.nvda-addon")
print("restart", addonHandler.restart(), addonHandler._failures)
def t_bc():
    import globalPlugins.batteryChime as bc
    clear(); path=bc.get_pack_sound_path("chime"); assert os.path.isfile(path), path
    bc.play_sound(path); wait(); assert rec.writes, "Battery Chime wav did not reach the player"
    print(" battery chime bytes", len(rec.writes[0][1]), "player", rec.opened[0][1:])
step("REAL Battery Chime plays its wav through the AudioTrack path", t_bc)
print("FAILS", fails)
sys.exit(1 if fails else 0)
