"""2.2: the real Navigation Sounds add-on. Open its settings panel, change the choices the way
the phone form does (index values), press OK, and check nothing is lost and no error shows.
ADDON_TARGETS=/tmp/targets python3 tests/test_v22_nav.py"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_fleet as tf

fails = 0


def check(label, ok, extra=""):
	global fails
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ("" if ok else "  " + str(extra)))


def main():
	tf.fresh()
	androidApi, screen = tf.setup()
	androidApi.setService(screen)
	import addonHandler, gui, wx, config
	from nvidiator import bridge
	addonHandler.initialize(os.path.join(tf.HOME, "addons"))
	addonHandler.installBundle(os.path.join(os.environ.get("ADDON_TARGETS", "/tmp/targets"), "navSounds.nvda-addon"))
	addonHandler.restart()
	panels = json.loads(bridge.addonSettingsPanels())
	p = [x for x in panels if "navigation" in x["title"].lower()][0]
	forms = []
	screen.pyShowForm = lambda payload: forms.append(json.loads(payload))
	screen.pyUpdateForm = lambda payload: forms.append(json.loads(payload))
	r = json.loads(bridge.showAddonSettingsPanel(p["id"]))
	check("panel opens", r.get("ok"), r)
	form = forms[0]
	token = form["token"]
	ws = form["widgets"]
	for i, w in enumerate(ws):
		print(i, w.get("t"), w.get("label"), w.get("value"), (w.get("options") or [])[:8])
	sec = config.conf.get("NavigationSounds")
	print("before", dict(sec))
	# the choices as the phone sends them: index values
	choices = [i for i, w in enumerate(ws) if w.get("t") in ("choice", "combo")]
	host = wx._forms[token]
	for i in choices:
		n = len(ws[i]["options"])
		host._onAction({"kind": "value", "i": i, "value": min(1, n - 1)})
	vals = {str(i): w.get("value") for i, w in enumerate(ws)}
	host._onAction({"kind": "std", "b": "ok", "values": {str(i): (1 if i in choices else w.get("value")) for i, w in enumerate(ws)}})
	print("after", dict(config.conf.get("NavigationSounds")))
	print("SPOKEN", screen.spoken[-5:])
	check("no save error spoken", not any("save" in s.lower() or "not found" in s.lower() for s in screen.spoken), screen.spoken[-5:])
	check("soundType is not empty", bool(config.conf.get("NavigationSounds")["soundType"]))
	check("typing type is not empty", bool(config.conf.get("NavigationSounds")["type"]))
	config.conf.flush()
	print("SAVED", open(os.path.join(tf.HOME, "addons", ".settings.json")).read()[:600])
	# an old bad save: empty names stored; they must repair to the defaults at the next start
	sp = os.path.join(tf.HOME, "addons", ".settings.json")
	d = json.load(open(sp)); d["NavigationSounds"]["soundType"] = ""; d["NavigationSounds"]["type"] = ""
	json.dump(d, open(sp, "w"))
	# second run: same files, new interpreter state
	for mod in list(sys.modules):
		if mod == "config" or mod.startswith(("wx", "nvidiator", "addonHandler", "globalPlugins", "NVDAState", "gui", "ui", "speech", "tones", "logHandler", "core")):
			del sys.modules[mod]
	from nvidiator import compat
	compat.install(); compat.setAddonsDir(os.path.join(tf.HOME, "addons"))
	from nvidiator import androidApi as a2
	a2.setService(screen)
	import addonHandler as ah, config as c2
	ah.initialize(os.path.join(tf.HOME, "addons"))
	ah.restart()
	import globalPluginHandler
	plug = [g for g in globalPluginHandler.runningPlugins if "NavigationSounds" in type(g).__module__][0]
	try:
		d = plug.loc_nav_sounds
		check("after restart loc_nav_sounds resolves", d.is_dir(), d)
	except Exception as e:
		check("after restart loc_nav_sounds resolves", False, repr(e))
	# sound: the add-on's own player must hand audio to the service
	import time
	got = []
	for name in dir(screen.__class__):
		pass
	class Spy:
		def __getattr__(self, n):
			def f(*a, **k):
				got.append(n)
				return 0
			return f
	import types
	for n in ("pyPcmWrite", "pyPcmStart", "pyPlayWave", "pyPlayWaveFile", "pyPlayPcm", "pyPcmOpen"):
		setattr(screen, n, lambda *a, _n=n, **k: got.append(_n) or 0)
	time.sleep(2)
	plug.cfg_sounds = True
	plug.cache_sounds(); time.sleep(3)
	import logging
	print("entries", len(plug._collect_sound_entries()))
	from nvidiator import androidApi as _aa
	try:
		from audio import AudioCache
	except Exception:
		AudioCache = None
	import sys as _s
	am = [m for n_, m in _s.modules.items() if n_.endswith("NavigationSounds.audio")]
	try:
		print("loadtry", am[0].AudioCache.from_file(plug._collect_sound_entries()[0][1], 100))
	except BaseException as e_:
		import traceback; traceback.print_exc()
	print("DBG", plug.loc_nav_sounds, list(plug.loc_nav_sounds.glob("*.wav"))[:2], len(plug.audio_manager.cache))
	snd = sorted(plug.nav_sounds)
	check("empty stored names repair to defaults", c2.conf["NavigationSounds"]["soundType"] == "default", dict(c2.conf["NavigationSounds"]))
	print("nav sounds loaded:", len(snd))
	check("nav sounds are loaded from the chosen theme", len(snd) > 3, len(snd))
	if snd:
		plug.audio_manager.play(snd[0])
		time.sleep(1)
		print("service calls:", got[:6])
		check("playing a nav sound reaches the service", bool(got), got)
	print("FAILS", fails)
	return fails


sys.exit(main())
