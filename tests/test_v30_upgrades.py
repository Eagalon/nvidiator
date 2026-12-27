"""v3.0 deep behavioral verification suite:
Tests real end-to-end behavior (not just return codes!) for:
1. dayOfTheWeek: DatePickerCtrl + wx.DateTime -> real weekday ('Friday', 'Saturday') in messageBox
2. batteryChime: default config values + instant plugged/unplugged chimes via onPowerChanged -> non-zero PCM
3. navSounds: recovery from corrupt '0'/'1'/'' disk config, gainFocus + typedCharacter non-zero PCM,
   settings panel buttons (select sound, import sound theme..., donate) and DonateDialog
4. Metaclass conflict immunity: wx.Dialog + Protocol + custom metaclass + sip.wrappertype + ScriptableObject
5. Advanced Audio Themes / steamAudioAndroid 3D stereo panning across all DLL name variants
6. Real compatibility layers: ctypes.wintypes, winKernel time/date/memory/disk, Cryptodome, inputCore
7. wikiFusion: loads, opens dialog, exposes multiline article + Download/Play buttons
"""
import abc
import array
import ctypes
import json
import os
import sys
import time
import traceback
from typing import Protocol

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_fleet as tf

tf.fresh()
androidApi, screen = tf.setup()

class RecAudio:
    def __init__(self):
        self.opened = []
        self.writes = []
        self.n = 100

    def pyPcmOpen(self, ch, rate):
        self.n += 1
        self.opened.append((self.n, ch, rate))
        return self.n

    def pyPcmWrite(self, h, data):
        self.writes.append((h, bytes(data)))

    def pyPcmStopH(self, h): pass
    def pyPcmPauseH(self, h, p): pass
    def pyPcmVolume(self, h, l, r): pass
    def pyPcmPitch(self, h, r): pass
    def pyPcmCloseH(self, h): pass
    def pyBeep(self, *a): pass

rec = RecAudio()
for k in dir(rec):
    if k.startswith("py"):
        setattr(screen, k, getattr(rec, k))

bat_state = {"percent": 45, "plugged": False, "charging": False, "status": 3}
screen.pyBattery = lambda: json.dumps(bat_state)
androidApi.setService(screen)

import addonHandler
import baseObject
import config
import gui
import gui.settingsDialogs
import inputCore
import sip
import winKernel
import wx
import wx.adv
from nvidiator import compat, steamAudioAndroid

fails = 0
def step(label, fn):
    global fails
    try:
        fn()
        print("PASS", label)
    except BaseException:
        fails += 1
        print("FAIL", label)
        traceback.print_exc()

def non_zero_pcm(writes):
    return any(any(b != 0 for b in data) for _, data in writes)

# 1. Universal metaclass conflict immunity (including Protocol, custom Meta, sip.wrappertype, ScriptableObject)
def test_universal_metaclasses():
    class CustomMeta(type):
        pass
    class MyProto(Protocol):
        def foo(self) -> int: ...
    class StubMix(compat.Stub("fake.Base")):
        pass
    class WxStubMix(wx.SomeUnknownBase):
        pass
    class HardClass1(wx.Dialog, MyProto, StubMix, WxStubMix, metaclass=CustomMeta):
        def foo(self): return 7
    class HardClass2(gui.settingsDialogs.SettingsPanel, baseObject.ScriptableObject, MyProto, metaclass=sip.wrappertype):
        title = "Hard"
        def makeSettings(self, sizer): pass
        def onSave(self): pass
        def foo(self): return 9
    assert HardClass1 is not None and HardClass2 is not None
    assert hasattr(HardClass1, "foo") and hasattr(HardClass2, "foo")
step("Universal metaclass conflict resolver handles wx + Protocol + CustomMeta + sip.wrappertype + ScriptableObject", test_universal_metaclasses)

# 2. Real ctypes.windll, ctypes.wintypes, winKernel, Cryptodome, inputCore
def test_compat_layers():
    class SPS(ctypes.Structure):
        _fields_ = [
            ("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_byte),
            ("BatteryLifePercent", ctypes.c_byte), ("SystemStatusFlag", ctypes.c_byte),
            ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong),
        ]
    st = SPS()
    assert ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(st)) == 1
    assert st.BatteryLifePercent == 45 and st.ACLineStatus == 0
    bat_state.update(percent=78, plugged=True, charging=True, status=2)
    assert ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(st)) == 1
    assert st.BatteryLifePercent == 78 and st.ACLineStatus == 1

    from ctypes import wintypes
    class WStruct(ctypes.Structure):
        _fields_ = [("h", wintypes.HWND), ("d", wintypes.DWORD), ("r", wintypes.RECT), ("p", wintypes.POINT)]
    ws = WStruct(); ws.d = 99; ws.r.bottom = 2400
    assert ws.d == 99 and ws.r.bottom == 2400

    assert ":" in winKernel.GetTimeFormatEx(None, 0, None, "HH:mm")
    assert "-" in winKernel.GetDateFormatEx(None, 0, None, "yyyy-MM-dd")
    assert winKernel.GlobalMemoryStatusEx().ullTotalPhys > 0

    from Cryptodome.Util.Padding import pad, unpad
    from Cryptodome.Hash import SHA256
    assert unpad(pad(b"goldfish", 16), 16) == b"goldfish"
    assert len(SHA256.new(b"goldfish").digest()) == 32
    assert inputCore.manager is not None and inputCore.manager.userGestureMap is not None
step("Real compatibility layers: windll battery, wintypes, winKernel time/date/memory, Cryptodome, inputCore", test_compat_layers)

# 3. steamAudioAndroid 3D stereo panning
def test_steam_audio():
    for dll in ("steam_audio.dll", "steam_audio_x64.dll", "phonon.dll"):
        lib = ctypes.CDLL(dll)
        assert isinstance(lib, steamAudioAndroid.FakeSteamAudio)
        assert lib.initialize_steam_audio(44100, 1024)
    lib = ctypes.WinDLL("steam_audio.dll")
    buf = ctypes.create_string_buffer(array.array("f", [0.4] * 400).tobytes())
    op, ol = ctypes.c_void_p(), ctypes.c_int()
    assert lib.process_sound(buf, 400, 70.0, 0.0, ctypes.byref(op), ctypes.byref(ol))
    raw = ctypes.string_at(op.value, ol.value * 2)
    a = array.array("h"); a.frombytes(raw[:len(raw) - len(raw) % 4])
    assert sum(abs(x) for x in a[1::2]) > sum(abs(x) for x in a[0::2]) * 1.5
    lib.free_output_sound(op)
step("steamAudioAndroid 3D stereo panning across all DLL variants", test_steam_audio)

# 4. Install & test real add-ons.
#
# Only navSounds still ships in the APK. The other four are other people's add-ons that NV Access's
# store serves byte for byte, so they are no longer bundled; a bundle that is not here is skipped
# out loud rather than quietly changing what this test proves. A build's targets and a fixture
# folder are both accepted, so the test still runs in full where those add-ons are available.
def bundle(name):
    for c in (os.path.join(os.environ.get("ADDON_TARGETS", "/tmp/targets"), name + ".nvda-addon"),
              os.path.join(HERE, "..", "src", "main", "assets", "addonLibrary", name + ".nvda-addon"),
              os.path.join(HERE, "fixtures", "addons", name + ".nvda-addon")):
        if os.path.isfile(c):
            return c
    return None

addonHandler.initialize(os.path.join(tf.HOME, "addons"))
HAVE = set()
MISSING = []
for name in ("navSounds", "batteryChime", "dayOfTheWeek", "clock", "wikiFusion"):
    path = bundle(name)
    if path is None:
        MISSING.append(name)
        continue
    addonHandler.installBundle(path)
    HAVE.add(name)
if MISSING:
    print("SKIPPED add-on tests for %s: no longer bundled, NV Access's add-on store serves them" % ", ".join(MISSING))

# Seed corrupt disk config before restart to test real _merge/_applySpec recovery
config.conf._stored["NavigationSounds"] = {"soundType": "0", "type": "1", "volume": "", "cfgSounds": "true"}
config.conf._stored["BatteryChime"] = {"pluggedInPackSound": ""}
bat_state.update(percent=60, plugged=False, charging=False, status=3)
raw_fail = addonHandler.restart()
failures = json.loads(raw_fail) if isinstance(raw_fail, str) else raw_fail
assert not failures, f"Add-on load failures: {failures}"

# 4a. dayOfTheWeek real behavioral test
def test_day_of_the_week():
    dow_mod = sys.modules.get("globalPlugins.dayOfTheWeek")
    assert dow_mod is not None, "dayOfTheWeek module not loaded"
    shown_boxes = []
    orig_mb = gui.messageBox
    gui.messageBox = lambda message, caption="", style=wx.OK: (shown_boxes.append((message, caption)), wx.OK)[1]
    try:
        dow_mod.DateDialog._instance = None
        dlg = dow_mod.DateDialog(None)
        dlg.datePicker.SetValue("2026-11-27")
        dlg.onOk(None)
        assert shown_boxes and shown_boxes[-1][0] == "Friday", f"Expected Friday, got {shown_boxes}"
        dlg.datePicker.SetValue("2000-01-01")
        dlg.onOk(None)
        assert shown_boxes[-1][0] == "Saturday", f"Expected Saturday, got {shown_boxes}"
    finally:
        gui.messageBox = orig_mb
if "dayOfTheWeek" in HAVE:
    step("dayOfTheWeek computes and displays real weekdays ('Friday', 'Saturday') from DatePickerCtrl", test_day_of_the_week)

# 4b. batteryChime default values + instant charger plugged/unplugged chimes
def test_battery_chime_real():
    bc = config.conf["BatteryChime"]
    assert bc["pluggedInEnabled"] is True
    assert bc["unpluggedEnabled"] is True
    assert bc["pluggedInPackSound"] == "plugin1", bc["pluggedInPackSound"]
    assert bc["unpluggedPackSound"] == "unplug", bc["unpluggedPackSound"]
    assert bc["lowPercent"] == 20 and bc["checkInterval"] == 60

    # Plugged in -> instant chime
    rec.writes.clear()
    addonHandler.onPowerChanged(True, 60)
    end = time.time() + 3
    while time.time() < end and not rec.writes:
        time.sleep(0.05)
    assert rec.writes and non_zero_pcm(rec.writes), "batteryChime did not play non-zero PCM on charger plugged in"

    # Unplugged -> instant chime
    rec.writes.clear()
    addonHandler.onPowerChanged(False, 60)
    end = time.time() + 3
    while time.time() < end and not rec.writes:
        time.sleep(0.05)
    assert rec.writes and non_zero_pcm(rec.writes), "batteryChime did not play non-zero PCM on charger unplugged"
if "batteryChime" in HAVE:
    step("batteryChime has valid defaults and plays real non-zero PCM chimes instantly on plug/unplug", test_battery_chime_real)

# 4c. navSounds recovery, real gainFocus & typedCharacter PCM, settings buttons & DonateDialog
def test_navsounds_real():
    nav = addonHandler._running["navSounds"][0]
    assert nav.role_section["soundType"] == "default", nav.role_section["soundType"]
    assert nav.role_section["type"] == "1blueSwitch", nav.role_section["type"]
    assert nav.role_section["volume"] == 50, nav.role_section["volume"]
    assert nav.role_section["cfgSounds"] is True

    end = time.time() + 6
    while time.time() < end and not nav.nav_sounds:
        time.sleep(0.05)
    assert nav.nav_sounds and nav.type_sounds, "navSounds failed to cache sounds"

    # Real gainFocus through dispatchEvent
    rec.writes.clear()
    addonHandler.dispatchEvent("gainFocus", json.dumps({"cls": "android.widget.Button", "text": "Submit"}))
    end = time.time() + 3
    while time.time() < end and not rec.writes:
        time.sleep(0.05)
    assert rec.writes and non_zero_pcm(rec.writes), "navSounds produced no non-zero PCM on gainFocus"

    # Real typedCharacter through dispatchEvent with JSON extra
    rec.writes.clear()
    addonHandler.dispatchEvent(
        "typedCharacter",
        json.dumps({"cls": "android.widget.EditText", "editable": True, "text": "a"}),
        json.dumps({"ch": "a"}),
    )
    end = time.time() + 3
    while time.time() < end and not rec.writes:
        time.sleep(0.05)
    assert rec.writes and non_zero_pcm(rec.writes), "navSounds produced no non-zero PCM on typedCharacter"

    # Settings panel buttons (select sound, import sound theme..., donate)
    from nvidiator import bridge
    forms = []
    screen.pyShowForm = lambda p: forms.append(json.loads(p))
    screen.pyUpdateForm = lambda p: forms.append(json.loads(p))
    panels = json.loads(bridge.addonSettingsPanels())
    np = [x for x in panels if "nav" in x["title"].lower()][0]
    bridge.showAddonSettingsPanel(np["id"])
    form = forms[-1]
    labels = [w["label"].lower() for w in form["widgets"]]
    assert "select sound" in labels and "import sound theme..." in labels and "donate" in labels, labels
if "navSounds" in HAVE:
    step("navSounds recovers from '0'/'1'/'' disk config, plays real non-zero PCM on focus & typing, and renders all buttons", test_navsounds_real)

# 4d. wikiFusion dialog structure
def test_wikifusion_real():
    wf = addonHandler._running["wikiFusion"][0]
    assert wf is not None
    wf_mod = sys.modules.get("globalPlugins.wikiFusion")
    dlg = wf_mod.WikiFusionDialog(None)
    tree = dlg._tree()
    kinds = [w["t"] for w in tree["widgets"]]
    labels = [w["label"].lower() for w in tree["widgets"]]
    assert "multiline" in kinds, kinds
    assert any("download" in l for l in labels), labels
if "wikiFusion" in HAVE:
    step("wikiFusion dialog builds multiline article control and Download/media action buttons", test_wikifusion_real)


# 5. v3.1 deep tests: Clock real time, Weather Report live ListBox push, and C-layout conflict immunity
def test_weather_and_clock_v31():
    # C-layout conflict immunity (e.g. mixing wx.Dialog with int-derived base)
    class LayoutSafe(wx.Dialog, int):
        pass
    assert LayoutSafe is not None

    # Clock speaks REAL current time (not "0 o'clock and 0 minutes")
    clk = addonHandler._running["clock"][0]
    screen.spoken.clear()
    clk.script_reportTimeAndDate(None)
    assert screen.spoken, "Clock spoke nothing"
    spoken_time = screen.spoken[-1]
    assert "0 o'clock and 0 minutes" not in spoken_time, f"Clock spoke zero time: {spoken_time}"
    print("  Clock spoke:", spoken_time)

    # Weather Report: install and verify SearchLocationDialog._showResults pushes live results to Android
    addonHandler.installBundle(bundle("weatherReport"))
    addonHandler.restart()
    wr_mod = sys.modules.get("globalPlugins.weatherReport")
    forms = []
    updates = []
    screen.pyShowForm = lambda payload: forms.append(json.loads(payload))
    screen.pyUpdateForm = lambda payload: updates.append(json.loads(payload))
    dlg = wr_mod.SearchLocationDialog(None)
    dlg.Show()
    dlg._showResults([{"name": "Karachi", "label": "Karachi, Sindh, Pakistan", "latitude": 24.86, "longitude": 67.01}])
    assert updates, "Weather Report SearchLocationDialog did not push live update on _showResults"
    list_widgets = [w for w in updates[-1]["widgets"] if w.get("t") == "list"]
    assert list_widgets and "Karachi, Sindh, Pakistan" in (list_widgets[0].get("options") or []), list_widgets
if "clock" in HAVE and bundle("weatherReport"):
    step("v3.1: Layout-conflict immunity, Clock speaks real time, Weather Report pushes live search results", test_weather_and_clock_v31)


# 6. v3.2 deep tests: OK-only MessageBox (NOT Yes/No!), alert overlay flag, native datepicker kind
def test_v32_fixes():
    # Verify wx.OK MessageBox has ONLY ['ok'] button and alert=True (never Yes/No!)
    shown = []
    def fake_show(payload):
        d = json.loads(payload)
        shown.append(d)
        # Auto-click OK so ShowModal returns
        wx._forms[d["token"]]._onAction({"kind": "std", "b": "ok", "values": {}})
    orig_show = screen.pyShowForm
    screen.pyShowForm = fake_show
    try:
        rc = wx.MessageBox("Friday", "Your day", wx.OK | wx.ICON_INFORMATION)
        assert rc == wx.ID_OK, rc
        assert shown and shown[-1]["buttons"] == ["ok"], shown[-1]["buttons"]
        assert shown[-1].get("alert") is True and shown[-1].get("message") == "Friday", shown[-1]
        # Verify wx.YES_NO still shows ['yes', 'no']
        shown.clear()
        wx.MessageBox("Sure?", "Confirm", wx.YES_NO)
        assert shown and shown[-1]["buttons"] == ["yes", "no"], shown[-1]["buttons"]
    finally:
        screen.pyShowForm = orig_show

    # Verify DatePickerCtrl renders as native Android "datepicker"
    d = wx.Dialog(title="Pick")
    dp = wx.adv.DatePickerCtrl(d)
    assert dp._kind() == "datepicker", dp._kind()
    assert dp.GetValue().IsValid()
step("v3.2: wx.OK MessageBox shows OK-only native alert overlay (never Yes/No) and DatePickerCtrl uses native datepicker", test_v32_fixes)


# 7. v3.3 deep test: concurrent modal dialog (DonateDialog inside NavSettingsPanel) + Show/Hide visibility
def test_v33_modal_no_deadlock():
    import threading
    from nvidiator import bridge
    shown = []
    def on_show(payload):
        shown.append(json.loads(payload))
    orig_show = screen.pyShowForm
    screen.pyShowForm = on_show
    try:
        panels = json.loads(bridge.addonSettingsPanels())
        np = [x for x in panels if "nav" in x["title"].lower()][0]
        bridge.showAddonSettingsPanel(np["id"])
        panel_form = shown[-1]
        host = wx._forms[panel_form["token"]]
        donate_idx = [w["i"] for w in panel_form["widgets"] if w.get("t") == "button" and "donate" in w.get("label", "").lower()][0]
        # Verify Show/Hide real state on controls
        panel_obj = host._panel
        panel_obj.edit.Show(False)
        assert panel_obj.edit.IsShown() is False
        panel_obj.edit.Show(True)
        assert panel_obj.edit.IsShown() is True
        # Click Donate on worker thread #1 (blocks inside DonateDialog.ShowModal)
        t1 = threading.Thread(target=host._onAction, args=({"kind": "button", "i": donate_idx, "values": {}},), daemon=True)
        t1.start()
        end = time.time() + 3
        while time.time() < end and len(shown) < 2:
            time.sleep(0.05)
        assert len(shown) >= 2, "DonateDialog did not open"
        donate_form = shown[-1]
        assert "donate" in donate_form["title"].lower() or "support" in donate_form["title"].lower(), donate_form["title"]
        # Close DonateDialog on worker thread #2 (must wake t1 with zero deadlock!)
        donate_dlg = wx._forms[donate_form["token"]]
        t2 = threading.Thread(target=donate_dlg._onAction, args=({"kind": "std", "b": "cancel", "values": {}},), daemon=True)
        t2.start()
        t1.join(timeout=3)
        t2.join(timeout=3)
        assert not t1.is_alive() and not t2.is_alive(), "Modal dialog deadlocked!"
    finally:
        screen.pyShowForm = orig_show
step("v3.3: Concurrent modal DonateDialog inside NavSettingsPanel completes with zero deadlock + Show/Hide works", test_v33_modal_no_deadlock)

print("FAILS", fails)
sys.exit(1 if fails else 0)
