import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import test_fleet as tf
tf.fresh(); androidApi, screen = tf.setup(); androidApi.setService(screen)
import json
screen.pyBattery = lambda: json.dumps({"percent": 42, "plugged": True, "status": 2})
import addonHandler
addonHandler.initialize(os.path.join(tf.HOME, "addons"))
addonHandler.installBundle("/tmp/targets/batteryChime.nvda-addon")
addonHandler.restart()
import globalPlugins.batteryChime as bc
p, ch = bc.get_battery_percent(); print("chime says", p, ch)
import winKernel, ctypes, winsound
s = winKernel.getPowerStatus(); print(s.ACLineStatus, s.BatteryFlag, s.BatteryLifePercent)
s2 = winKernel.get_power_status(); 
ok = (p, ch) == (42, True) and s.BatteryLifePercent == 42 and s.ACLineStatus == 1 and s.BatteryFlag & 8
screen.pyBattery = lambda: json.dumps({"percent": 20, "plugged": False, "status": 3})
p2, ch2 = bc.get_battery_percent(); print("unplugged", p2, ch2)
ok = ok and (p2, ch2) == (20, False)
screen.pyBeep=lambda *a: None; screen.pyPlaySound=lambda *a: None; screen.pyPlayFile=lambda *a: None
winsound.Beep(800, 10); winsound.MessageBeep(); 
import nvwave; print("nvwave.playWaveFile", hasattr(nvwave, "playWaveFile"))
import winreg
k = winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Software\\Test"); winreg.SetValueEx(k, "a", 0, winreg.REG_SZ, "x"); print(winreg.QueryValueEx(k, "a"))
print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
