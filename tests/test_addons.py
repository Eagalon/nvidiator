"""Desktop tests for Nvidiator's add-on support (run with Python 3.11+).

python3 tests/test_addons.py

Builds small .nvda-addon packages, installs them with addonHandler, and checks loading, a gesture
running an add-on script, initTranslation, enable/disable/remove, that an add-on which cannot load
is turned off with a plain reason instead of stopping the screen reader, and that a command which
raises is reported without taking its add-on down with it.
"""
import json, os, shutil, sys, tempfile, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src", "main", "python"))
from nvidiator import bridge, androidApi

APPDIR = os.path.join(HERE, "..", "src", "main", "assets", "nvda")
fails = 0
def check(label, got, want):
    global fails
    ok = got == want
    if not ok:
        fails += 1
    print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


class FakeService:
    def __init__(self):
        self.spoken, self.beeps, self.files = [], [], []
    def pySpeak(self, text, interrupt): self.spoken.append(text)
    def pyBeep(self, hz, ms, l, r): self.beeps.append((hz, ms))
    def pyPlaySound(self, name): self.files.append(name)
    def pyPlayFile(self, path): self.files.append(path)
    def pyCancelSpeech(self): pass


GOOD = '''
import globalPluginHandler, ui, tones, addonHandler, api, speech, scriptHandler
from scriptHandler import script
addonHandler.initTranslation()

class GlobalPlugin(globalPluginHandler.GlobalPlugin):
    def __init__(self):
        super().__init__()
        ui.message("hello loaded")

    @script(description=_("Says hee-haw"), gesture="kb:NVDA+shift+h")
    def script_bray(self, gesture):
        tones.beep(440, 50)
        ui.message(_("Hee-haw"))

    __gestures = {"ts:3finger_double_tap": "bray"}

    def terminate(self):
        ui.message("hello stopped")
'''

BROKEN_IMPORT = '''
import globalPluginHandler
import somePackageThatIsNotInstalled  # a real third-party library the add-on forgot to ship
class GlobalPlugin(globalPluginHandler.GlobalPlugin):
    pass
'''

BROKEN_SCRIPT = '''
import globalPluginHandler, ui
from scriptHandler import script
class GlobalPlugin(globalPluginHandler.GlobalPlugin):
    @script(gesture="kb:NVDA+shift+b")
    def script_boom(self, gesture):
        raise RuntimeError("boom")

    @script(gesture="kb:NVDA+shift+k")
    def script_fine(self, gesture):
        ui.message("still here")
'''


def makeBundle(dirpath, name, summary, plugin, extra=None):
    path = os.path.join(dirpath, name + ".nvda-addon")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("manifest.ini", 'name = %s\nsummary = "%s"\nversion = 1.0\nauthor = "Iron Donkey <a@b.c>"\n'
                   'description = """A test\nadd-on."""\nminimumNVDAVersion = 2023.1\n\n[translations]\n' % (name, summary))
        z.writestr("globalPlugins/%s.py" % name, plugin)
        for k, v in (extra or {}).items():
            z.writestr(k, v)
    return path


def makeMo(msgs):
    """A minimal GNU .mo file."""
    import struct
    keys = sorted(msgs)
    ids = b"".join(k.encode() + b"\0" for k in keys)
    strs = b"".join(msgs[k].encode() + b"\0" for k in keys)
    n = len(keys)
    koff = 7 * 4 + 16 * n
    voff = koff + len(ids)
    kt, vt, o1, o2 = [], [], 0, 0
    for k in keys:
        kt += [len(k.encode()), koff + o1]; o1 += len(k.encode()) + 1
        vt += [len(msgs[k].encode()), voff + o2]; o2 += len(msgs[k].encode()) + 1
    return struct.pack("Iiiiiii", 0x950412de, 0, n, 7 * 4, 7 * 4 + 8 * n, 0, 0) + struct.pack("%di" % (2 * n), *kt) + struct.pack("%di" % (2 * n), *vt) + ids + strs


assert bridge.init(APPDIR, "de") == "de"
svc = FakeService()
androidApi.setService(svc)
import addonHandler

tmp = tempfile.mkdtemp()
try:
    addonsDir = os.path.join(tmp, "addons")
    check("no add-ons at first", json.loads(addonHandler.initialize(addonsDir)), [])
    check("empty list", json.loads(addonHandler.listAddons()), [])

    # manifest parsing
    m = addonHandler.parseManifest('name = x\nsummary = "X thing"\ndescription = """line1\nline2"""\nversion = 2.0 # c\n[translations]\nname = no')
    check("manifest parse", (m["name"], m["summary"], m["description"], m["version"]), ("x", "X thing", "line1\nline2", "2.0"))

    good = makeBundle(tmp, "hello", "Hello add-on", GOOD, {"locale/de/LC_MESSAGES/nvda.mo": makeMo({"Hee-haw": "I-ah", "Says hee-haw": "Sagt I-ah"})})
    check("bundle info", json.loads(addonHandler.bundleInfo(good))["summary"], "Hello add-on")
    check("install returns name", addonHandler.installBundle(good), "hello")
    check("restart pending after install", addonHandler.isRestartPending(), True)
    check("not running before restart", addonHandler.getRunningAddons(), [])
    check("restart loads, no failures", json.loads(addonHandler.restart()), [])
    check("plugin spoke on load", svc.spoken[-1], "hello loaded")
    check("running after restart", [a.name for a in addonHandler.getRunningAddons()], ["hello"])
    check("script by decorator gesture", addonHandler.executeGesture("kb:shift+NVDA+H"), True)
    check("translated with initTranslation", svc.spoken[-1], "I-ah")
    check("script beeped", svc.beeps[-1], (440.0, 50))
    check("script by __gestures", addonHandler.executeGesture("ts:3finger_double_tap"), True)
    check("unbound gesture", addonHandler.executeGesture("kb:NVDA+shift+z"), False)
    binds = json.loads(addonHandler.gestureBindings())
    check("bindings listed", sorted(b["gesture"] for b in binds), ["kb:nvda+shift+h", "ts:3finger_double_tap"])
    check("binding description translated", [b["description"] for b in binds if b["gesture"] == "kb:nvda+shift+h"], ["Sagt I-ah"])

    addonHandler.setEnabled("hello", False)
    check("disabled status", json.loads(addonHandler.listAddons())[0]["status"], "disabled")
    addonHandler.restart()
    check("terminate ran", "hello stopped" in svc.spoken, True)
    check("disabled add-on not running", addonHandler.executeGesture("kb:NVDA+shift+h"), False)
    addonHandler.setEnabled("hello", True)
    addonHandler.restart()
    check("re-enabled runs", addonHandler.executeGesture("kb:NVDA+shift+h"), True)

    # An add-on that needs a library that is not there now runs anyway: the import becomes a
    # stand-in that reports itself in the add-on's unsupported list, and the others keep running.
    addonHandler.installBundle(makeBundle(tmp, "winonly", "Windows thing", BROKEN_IMPORT))
    check("nothing failed at start", json.loads(addonHandler.restart()), [])
    entries = {a["name"]: a for a in json.loads(addonHandler.listAddons())}
    check("stubbed add-on kept enabled", (entries["hello"]["status"], entries["winonly"]["status"]),
          ("enabled", "enabled"))
    check("stubbed add-on runs", entries["winonly"]["running"], True)
    check("its missing module is listed",
          any("somePackageThatIsNotInstalled" in u for u in entries["winonly"]["unsupported"]), True)
    check("good add-on still runs", addonHandler.executeGesture("kb:NVDA+shift+h"), True)
    check("clean next start", json.loads(addonHandler.restart()), [])

    # A command that raises is reported, and its add-on keeps running (NVIDIATOR-16). One broken
    # command used to turn the whole add-on off, which cost the person every other command it
    # offered, and Reload plugins could not bring it back because the disable was saved.
    addonHandler.installBundle(makeBundle(tmp, "boom", "Boom", BROKEN_SCRIPT))
    addonHandler.restart()
    try:
        addonHandler.executeGesture("kb:NVDA+shift+b")
        raised = None
    except addonHandler.AddonScriptError as e:
        raised = (e.addonName, e.reason)
    check("a command that raises is reported", raised, ("boom", "That command failed: RuntimeError: boom"))
    entry = next(a for a in json.loads(addonHandler.listAddons()) if a["name"] == "boom")
    check("its add-on keeps running", (entry["status"], entry["running"]), ("enabled", True))
    svc.spoken.clear()
    check("its other commands still work",
          json.loads(addonHandler.runGesture("kb:NVDA+shift+k", "x")).get("handled"), True)
    check("the working command spoke", svc.spoken[-1], "still here")
    check("a reload clears the failure", json.loads(addonHandler.restart()), [])
    try:
        addonHandler.executeGesture("kb:NVDA+shift+b")
        raised = None
    except addonHandler.AddonScriptError as e:
        raised = (e.addonName, e.reason)
    check("the broken command is tried again after a reload", raised,
          ("boom", "That command failed: RuntimeError: boom"))

    # Bad packages
    bad = os.path.join(tmp, "bad.nvda-addon")
    open(bad, "wb").write(b"not a zip")
    try:
        addonHandler.installBundle(bad); got = "installed"
    except addonHandler.AddonError:
        got = "refused"
    check("invalid file refused", got, "refused")
    evil = os.path.join(tmp, "evil.nvda-addon")
    with zipfile.ZipFile(evil, "w") as z:
        z.writestr("manifest.ini", "name = evil\n")
        z.writestr("../../escape.txt", "x")
    try:
        addonHandler.installBundle(evil); got = "installed"
    except addonHandler.AddonError:
        got = "refused"
    check("path escape refused", (got, os.path.exists(os.path.join(tmp, "escape.txt"))), ("refused", False))

    addonHandler.remove("winonly")
    addonHandler.remove("boom")
    check("removed", [a["name"] for a in json.loads(addonHandler.listAddons())], ["hello"])
    check("state survives", os.path.isfile(os.path.join(addonsDir, ".state.json")), True)

    # The Add-ons screen: list the scripts, run one, and give one a touch gesture.
    lst = json.loads(addonHandler.scriptList())
    check("menu list has the add-on", [a["name"] for a in lst], ["hello"])
    scripts = {s["script"]: s for s in lst[0]["scripts"]}
    check("script listed with its description", scripts["bray"]["doc"], "Sagt I-ah")
    check("one main script marked for the Tools menu", len([s for s in scripts.values() if s.get("first")]), 1)
    check("touch binding shown", scripts["bray"]["touch"], "ts:3finger_double_tap")
    check("keyboard binding shown", scripts["bray"]["keyboard"], "kb:nvda+shift+h")
    check("nothing assigned yet", scripts["bray"]["assigned"], "")

    # Run straight from the menu, no gesture needed.
    svc.beeps.clear()
    r = json.loads(addonHandler.runScript("hello", "bray"))
    check("menu run works", r.get("ok"), True)
    check("menu run beeped", svc.beeps[-1], (440.0, 50))
    check("menu run spoke", svc.spoken[-1], "I-ah")
    check("unknown script refused", json.loads(addonHandler.runScript("hello", "nope")).get("ok"), False)

    # Assign a touch gesture to the script, then the gesture runs it.
    check("assign accepted", json.loads(addonHandler.assignScriptGesture("hello", "bray", "ts:swipeUpRight"))["gesture"],
          "ts:swipeupright")
    check("only touch gestures assignable",
          "error" in json.loads(addonHandler.assignScriptGesture("hello", "bray", "kb:nvda+shift+j")), True)
    assigned = {s["script"]: s["assigned"] for s in json.loads(addonHandler.scriptList())[0]["scripts"]}
    check("assignment shown in the list", assigned["bray"], "ts:swipeupright")
    svc.beeps.clear()
    rr = json.loads(addonHandler.runGesture("ts:swipeUpRight", "swipe up then right"))
    check("assigned gesture runs the script", rr.get("handled"), True)
    check("assigned gesture beeped", svc.beeps[-1], (440.0, 50))
    binds = json.loads(addonHandler.gestureBindings())
    check("assignment listed with its gesture", "ts:swipeupright" in [b["gesture"] for b in binds], True)
    shown = next(b for b in binds if b.get("gesture") == "ts:swipeupright")
    check("binding entry carries its display fields",
          (shown.get("name"), shown.get("script"), bool(shown.get("description"))), ("hello", "bray", True))

    # The assignment lives in the state file, so it survives a restart.
    addonHandler.restart()
    rr = json.loads(addonHandler.runGesture("ts:swipeUpRight", "swipe up then right"))
    check("assignment survives a restart", rr.get("handled"), True)
    addonHandler.unassignScriptGesture("hello", "bray")
    check("removed assignment no longer runs",
          json.loads(addonHandler.runGesture("ts:swipeUpRight", "x")).get("handled"), False)

    # An add-on with its own settings window: openSettings is a command like any other.
    SETTINGSY = '''
import globalPluginHandler, ui, addonHandler
addonHandler.initTranslation()

class GlobalPlugin(globalPluginHandler.GlobalPlugin):
    def openSettings(self):
        """Open the settings"""
        ui.message("settings opened")
'''
    addonHandler.installBundle(makeBundle(tmp, "settingsy", "Settingsy", SETTINGSY))
    addonHandler.restart()
    entry = next(a for a in json.loads(addonHandler.scriptList()) if a["name"] == "settingsy")
    names = [s["script"] for s in entry["scripts"]]
    check("openSettings listed as a command", "openSettings" in names, True)
    svc.spoken.clear()
    r = json.loads(addonHandler.runScript("settingsy", "openSettings"))
    check("openSettings runs from the menu", r.get("ok"), True)
    check("openSettings spoke", svc.spoken[-1], "settings opened")

    # The bundled default add-on installs itself once and stays away once removed.
    dbundle = os.path.join(tmp, "bundled.nvda-addon")
    with zipfile.ZipFile(dbundle, "w") as z:
        z.writestr("manifest.ini", 'name = bundled\nsummary = "Bundled"\nversion = 1.0\n')
        z.writestr("globalPlugins/bundled.py",
                   "import globalPluginHandler\n"
                   "class GlobalPlugin(globalPluginHandler.GlobalPlugin):\n    pass\n")
    check("default installs once", addonHandler.installDefaultIfMissing(dbundle), "installed")
    check("second run leaves it alone", addonHandler.installDefaultIfMissing(dbundle), "marker")
    addonHandler.remove("bundled")
    check("removed default stays removed", addonHandler.installDefaultIfMissing(dbundle), "marker")

    # NVDA's wording in German for the add-on screens, with Nvidiator as the name (7.4)
    ui = json.loads(bridge.uiStrings())
    check("German Add-on Store title", ui["addonStoreTitle"], "Store f\u00fcr Nvidiator-Erweiterungen" if ui["addonStoreTitle"] != "Add-on Store" else "translated")
    check("German install from external", ui["installExternal"] != "Install from external source", True)
    check("German welcome title", ui["welcomeTitle"] != "Welcome to NVDA", True)
    check("German input gestures", ui["inputGesturesTitle"] != "Input Gestures", True)
finally:
    addonHandler.terminate()
    shutil.rmtree(tmp, ignore_errors=True)

print("%d failed" % fails)
sys.exit(1 if fails else 0)
