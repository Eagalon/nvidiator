"""Desktop tests for Nvidiator's add-on compatibility layer (run with Python 3.11+).

python3 tests/test_compat.py

Loads add-ons written the way real NVDA add-ons are written (wx dialogs, winUser calls, braille,
queueHandler, config specs, installTasks, ctypes.windll) and checks that they load, that their
speech and script parts work, that the Windows-only parts do nothing, and that the Add-on Store
is told which parts do nothing.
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
        self.spoken, self.beeps, self.files, self.forms = [], [], [], []
    def pySpeak(self, text, interrupt): self.spoken.append(text)
    def pyBeep(self, hz, ms, l, r): self.beeps.append((hz, ms))
    def pyPlaySound(self, name): self.files.append(name)
    def pyPlayFile(self, path): self.files.append(path)
    def pyCancelSpeech(self): pass

    def pyShowForm(self, payload):
        self.forms.append(payload)
        # Like the screen tapping OK on the newest form, so ShowModal returns.
        import wx as wxmod, json as _json, threading

        def tap():
            with wxmod._lock:
                tokens = list(wxmod._forms)
            if tokens:
                token = sorted(tokens, key=lambda t: int(t[4:]))[-1]
                wxmod._formAction(token, _json.dumps({"kind": "std", "b": "ok", "values": {}}))

        threading.Thread(target=tap, daemon=True).start()

    def pyUpdateForm(self, payload): pass
    def pyCloseForm(self, token): pass


# A typical add-on: GUI settings panel, menu item, braille, Windows calls, queued work, config spec.
TYPICAL = '''
import globalPluginHandler, ui, config, addonHandler, queueHandler, core, versionInfo, buildVersion
import wx, gui, winUser, ctypes, braille, textInfos, keyboardHandler, winVersion
from gui import guiHelper, nvdaControls
from gui.settingsDialogs import SettingsPanel, NVDASettingsDialog
from scriptHandler import script
from logHandler import log
import speech.priorities
from speech.priorities import Spri
from NVDAObjects.behaviors import Dialog
from config.configFlags import ShowMessages
from controlTypes import Role

addonHandler.initTranslation()
confspec = {"loud": "boolean(default=True)", "volume": "integer(default=7, min=0, max=10)", "name": "string(default='hee')"}
config.conf.spec["typical"] = confspec

class Panel(SettingsPanel):
    title = "Typical"
    def makeSettings(self, settingsSizer):
        helper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
        self.box = helper.addItem(wx.CheckBox(self, label="Loud"))
    def onSave(self):
        config.conf["typical"]["loud"] = self.box.GetValue()

class MyDialog(wx.Dialog):
    def __init__(self, parent):
        super().__init__(parent, title="x", style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        self.Bind(wx.EVT_BUTTON, self.onOk)
    def onOk(self, evt):
        self.EndModal(wx.ID_OK)

class GlobalPlugin(globalPluginHandler.GlobalPlugin):
    def __init__(self):
        super().__init__()
        NVDASettingsDialog.categoryClasses.append(Panel)
        self.menu = gui.mainFrame.sysTrayIcon.toolsMenu
        self.item = self.menu.Append(wx.ID_ANY, "Typical")
        gui.mainFrame.sysTrayIcon.Bind(wx.EVT_MENU, lambda e: None, self.item)
        user32 = ctypes.windll.user32
        self.hwnd = user32.GetForegroundWindow()
        if winUser.user32.GetKeyState(0x14):
            pass
        self.ver = (buildVersion.version_year, versionInfo.version_year)
        ui.message("typical loaded %s %s %s" % (config.conf["typical"]["volume"], config.conf["typical"]["name"], self.ver[0] >= 2024))

    @script(description="Say hi", gesture="kb:NVDA+shift+t")
    def script_hi(self, gesture):
        braille.handler.message("hi")
        queueHandler.queueFunction(queueHandler.eventQueue, ui.message, "queued hi")
        wx.CallAfter(ui.message, "after hi")
        core.callLater(10, ui.message, "later hi")
        keyboardHandler.KeyboardInputGesture.fromName("control+c").send()
        with gui.mainFrame.prePopup() as ctx:
            pass
        dlg = MyDialog(gui.mainFrame)
        dlg.ShowModal()
        dlg.Destroy()
        if winVersion.getWinVer() >= winVersion.WIN10:
            ui.message("never")
        ui.message("hi done")

    def terminate(self):
        NVDASettingsDialog.categoryClasses.remove(Panel)
'''

ONLY_SPEECH = '''
import globalPluginHandler, ui
class GlobalPlugin(globalPluginHandler.GlobalPlugin):
    def __init__(self):
        super().__init__()
        ui.message("plain loaded")
'''

TASKS = '''
import addonHandler, config
def onInstall():
    config.conf.spec["tasks"] = {"installed": "boolean(default=False)"}
    config.conf["tasks"]["installed"] = True
    import winreg  # Windows only; must not break the install
    winreg.CloseKey(0)
def onUninstall():
    raise RuntimeError("uninstall task failure must not stop removal")
'''

CTYPES_ADDON = '''
import globalPluginHandler, ctypes, ui
from ctypes import windll
class GlobalPlugin(globalPluginHandler.GlobalPlugin):
    def __init__(self):
        super().__init__()
        ui.message("ctypes %s" % bool(windll.kernel32.GetTickCount()))
'''


def makeBundle(dirpath, name, plugin, extra=None):
    path = os.path.join(dirpath, name + ".nvda-addon")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("manifest.ini", 'name = %s\nsummary = "%s"\nversion = 1.0\nauthor = "T <a@b.c>"\n' % (name, name))
        z.writestr("globalPlugins/%s.py" % name, plugin)
        for k, v in (extra or {}).items():
            z.writestr(k, v)
    return path


assert bridge.init(APPDIR, "en") == "en"
svc = FakeService()
androidApi.setService(svc)
import addonHandler

tmp = tempfile.mkdtemp()
try:
    addonsDir = os.path.join(tmp, "addons")
    addonHandler.initialize(addonsDir)

    # 1. A typical add-on with a GUI, Windows calls and braille loads and its speech part works.
    addonHandler.installBundle(makeBundle(tmp, "typical", TYPICAL))
    failed = json.loads(addonHandler.restart())
    check("typical add-on loads", failed, [])
    check("config spec defaults and versions seen", svc.spoken[-1], "typical loaded 7 hee True")
    check("script runs to the end", addonHandler.executeGesture("kb:NVDA+shift+t"), True)
    import time; time.sleep(0.15)
    check("speech from the script and its delayed calls",
          sorted(x for x in svc.spoken if "hi" in x), sorted(["hi done", "queued hi", "after hi", "later hi"]))
    check("Windows-only winVersion branch did nothing", "never" in svc.spoken, False)
    info = [a for a in json.loads(addonHandler.listAddons()) if a["name"] == "typical"][0]
    check("add-on still enabled", info["status"], "enabled")
    check("store is told which parts do nothing", any("winUser" in n or "braille" in n or "windll" in n or "gui" in n for n in info["unsupported"]), True)
    check("note list is short", len(info["unsupported"]) <= 6, True)

    # 2. Settings saved by an add-on survive a restart.
    import config
    config.conf["typical"]["volume"] = 3
    config.conf.save()
    check("settings file written", os.path.isfile(os.path.join(addonsDir, ".settings.json")), True)
    config.conf.pop("typical", None)
    config.conf.setStorage(os.path.join(addonsDir, ".settings.json"))
    check("settings read back", config.conf["typical"]["volume"], 3)

    # 3. A plain add-on has nothing to report.
    addonHandler.installBundle(makeBundle(tmp, "plain", ONLY_SPEECH))
    addonHandler.restart()
    plain = [a for a in json.loads(addonHandler.listAddons()) if a["name"] == "plain"][0]
    check("plain add-on has no unsupported notes", plain["unsupported"], [])

    # 4. from ctypes import windll works for add-ons, and only for add-ons.
    addonHandler.installBundle(makeBundle(tmp, "ctypesaddon", CTYPES_ADDON))
    check("ctypes add-on loads", json.loads(addonHandler.restart()), [])
    check("windll stand-in speaks without a crash", "ctypes True" in svc.spoken, True)
    import ctypes
    check("windll members do nothing", ctypes.windll.user32.anything() is not None, True)
    # 5. Nvidiator's own code never gets stand-ins.
    for name in ("msvcrt", "winreg", "wx.lib.newevent"):
        sys.modules.pop(name, None)
    try:
        import msvcrt; got = "imported"
    except ImportError:
        got = "refused"
    check("msvcrt stays missing for non-add-on code", got, "refused")
    import ui
    try:
        ui.thisDoesNotExist; got = "stand-in"
    except AttributeError:
        got = "AttributeError"
    check("missing ui name is an error for Nvidiator code", got, "AttributeError")

    # 6. installTasks run, and a failing task never stops install or removal.
    addonHandler.installBundle(makeBundle(tmp, "tasks", ONLY_SPEECH, {"installTasks.py": TASKS}))
    check("onInstall ran despite a Windows-only import inside", config.conf["tasks"]["installed"], True)
    addonHandler.remove("tasks")
    check("removed even though onUninstall raised", "tasks" in [a["name"] for a in json.loads(addonHandler.listAddons())], False)

    # 7. Stand-ins behave: false, empty, text empty, flags combine, subclassing works.
    from nvidiator import compat
    s = compat.Stub("x.y")
    check("stand-in is false", bool(s), False)
    check("stand-in text is empty", str(s), "")
    check("stand-in flags combine", (s | s) is s, True)
    check("stand-in iterates empty", list(s), [])
    class Sub(s):
        pass
    check("stand-in can be subclassed", Sub().anything.deeper() is not None, True)

    # 8. The Windows environment and ctypes names add-ons expect.
    import os as _os
    check("APPDATA exists and is writable", _os.path.isdir(_os.environ["APPDATA"]), True)
    check("TEMP points into the add-on data folder", _os.environ["TEMP"].startswith(_os.environ["APPDATA"][:len(_os.environ["TEMP"])]), True)
    import ctypes as _ct
    exec("from ctypes import *")  # must not raise
    ns = {}
    exec("from ctypes import *", ns)
    check("WINFUNCTYPE importable", callable(ns["WINFUNCTYPE"]), True)
    check("WINFUNCTYPE builds a prototype", callable(ns["WINFUNCTYPE"](None, ns["c_int"])()), True)
    check("WinDLL importable and stubbed", ns["WinDLL"]("x.dll").anything is not None, True)
    check("windll importable", ns["windll"] is not None, True)
    check("stand-in is a usable path", _os.path.join(s, "settings.ini").startswith(_os.environ["APPDATA"]), True)
    check("builtins _ exists", _("test") == "test", True)
    import synthDriverHandler as _sdh
    check("VoiceInfo works", _sdh.VoiceInfo("v", "Voice").displayName, "Voice")
    check("LanguageInfo works", _sdh.LanguageInfo("en").id, "en")
    check("settings factories exist", all(callable(getattr(_sdh.SynthDriver, f)) for f in
        ("VoiceSetting", "LanguageSetting", "RateSetting", "PitchSetting", "VolumeSetting",
         "RateBoostSetting", "InflectionSetting", "VariantSetting", "UseWasapiSetting",
         "PunctuationSilenceSetting")), True)
    check("synth notifications exist", (_sdh.synthIndexReached is not None and _sdh.synthDoneSpeaking is not None), True)
    check("findAndSetNextSynth exists", callable(_sdh.findAndSetNextSynth), True)
    check("legacy synth API present", (
        _sdh.synthChanged is not None and _sdh.pre_synthSpeak is not None
        and callable(_sdh.getSynthInstance) and callable(_sdh.getSynthDriver)
        and callable(_sdh.changeVoice) and _sdh.initialize() is True), True)
    from nvidiator import storeClient as _sc
    check("version compare", (_sc._isNewer("2026.11.0", "2026.4.5"), _sc._isNewer("1.0", "1.0"),
          _sc._isNewer("9.53", "9.52"), _sc._isNewer("9.52", "9.53")),
          (True, False, True, False))
    import speech.sayAll as _sayAll
    check("speech.sayAll exists", _sayAll.SayAllHandler.isRunning() is False, True)
    import winreg as _winreg
    k = _winreg.OpenKey(_winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\TimeZoneInformation")
    check("winreg gives the time zone name", len(k.QueryValueEx("TimeZoneKeyName")[0]) > 1, True)
    try:
        _winreg.OpenKey(_winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\MissingKey\Nope")
        raised = False
    except FileNotFoundError:
        raised = True
    check("winreg missing key raises FileNotFoundError", raised, True)
    import config as _config
    # The add-on pattern: isSet, assign {}, attach the spec.
    if not _config.conf["speech"].isSet("dengjen_neural_voices"):
        _config.conf["speech"]["dengjen_neural_voices"] = {}
    _config.conf["speech"]["dengjen_neural_voices"].spec.update({"volume": "integer(default=50)"})
    check("assigned section takes a spec", _config.conf["speech"]["dengjen_neural_voices"]["volume"], 50)
    _config.conf["speech"]["otherThing"] = {"key": 1}
    check("dict assignment becomes a Section with spec",
          (hasattr(_config.conf["speech"]["otherThing"], "spec"), _config.conf["speech"]["otherThing"]["key"]),
          (True, 1))
    check("isSet works", _config.conf["speech"].isSet("dengjen_neural_voices"), True)
    try:
        _config.conf["speech"]["neverThereIsNoSpec"]
        raised = False
    except KeyError:
        raised = True
    check("unknown key still raises KeyError", raised, True)
    import globalVars as _gv
    _gv.MAYBE = 1
    del _gv.MAYBE
    del _gv.NEVER_SET_EITHER
    check("lenient module delattr is quiet", True, True)

    # NVDAObjects now exposes NVDA's names at module level: Advanced Audio Themes reads
    # NVDAObjects.controlTypes.OutputReason, and imports NVDAObjects.window.winword.
    import NVDAObjects

    check("NVDAObjects.controlTypes exists", NVDAObjects.controlTypes.OutputReason.QUERY.name, "QUERY")
    from NVDAObjects.window import winword

    check("winword.WordDocument exists", isinstance(winword.WordDocument("x"), NVDAObjects.Window), True)
    import NVDAObjects.IAccessible as IAMod

    ia = IAMod.IAccessible(IAccessibleObject="obj", IAccessibleChildID=2, extra=5)
    check("IAccessible keeps its keywords", (ia.IAccessibleObject, ia.IAccessibleChildID, ia.extra), ("obj", 2, 5))
    check("no object from an Android event", IAMod.getNVDAObjectFromEvent(0, 0, 0), None)

    # speech.commands: add-ons subclass BaseCallbackCommand for their own commands.
    import speech.commands as cmds

    check("BaseCallbackCommand is a SpeechCommand", issubclass(cmds.BaseCallbackCommand, cmds.SpeechCommand), True)
    check("CallbackCommand subclasses it", issubclass(cmds.CallbackCommand, cmds.BaseCallbackCommand), True)
    ran = []
    cb = cmds.CallbackCommand(lambda: ran.append(1))
    cb.run()
    check("callback runs", ran, [1])

    # wx stubs can be subclassed and mixed with real wx classes (AAT's dialogs).
    import wx

    class Drop(wx.FileDropTarget):
        pass

    check("subclassing a wx stub works", issubclass(Drop, wx.FileDropTarget), True)
    check("drop target is made", Drop() is not None, True)
    check("OnDropFiles reports not handled", Drop().OnDropFiles(0, 0, []), False)
    from gui.dpiScalingHelper import DpiScalingHelperMixin, DpiScalingHelperMixinWithoutInit, scaleSize

    check("dpi scaleSize scales a pair", scaleSize(1, (10, 20)), (10, 20))
    check("dpi mixin without init scales", DpiScalingHelperMixinWithoutInit().scaleSize(15), 15)

    class Mixed(DpiScalingHelperMixinWithoutInit, wx.Dialog):
        pass

    check("mixin mixes with wx.Dialog", issubclass(Mixed, wx.Dialog), True)
finally:
    addonHandler.terminate()
    shutil.rmtree(tmp, ignore_errors=True)

print("%d failed" % fails)
sys.exit(1 if fails else 0)
