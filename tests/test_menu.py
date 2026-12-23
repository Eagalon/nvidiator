"""One Nvidiator menu, drawn by the screen reader over other apps, and a menu gesture that exists.

Run with Python 3:  python3 tests/test_menu.py

The original author's complaint was that on some phones the menu does not open, and that a second
menu was added instead of fixing it. Both were true of this tree:

- openMenu() started an Activity from the service. Android 10 restricted background activity
  starts and MIUI, ColorOS and Funtouch block them, without throwing, so nothing appeared.
- The fallback was a different, shorter menu (Settings, Gestures, Store, Health scan, Speech
  viewer, Console, Time, Battery, Exit, Close), so the user got a lesser menu than the one in
  the app, and never the full one.
- The fallback test was `NvdaMenuActivity.live.get() != null` against a WeakReference that is
  never cleared, so a menu killed by the ROM suppressed the fallback, and a slow start produced
  two menus at once.
- Separately, two of the three default menu gestures only exist on Android 11 and above, but
  Input gestures and the "you must keep a menu gesture" rule counted them anyway, so on Android
  10 the one gesture that works could be moved away and the menu became unreachable.

This checks the shape of the fix. The behaviour itself needs a device.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
JAVA = os.path.join(ROOT, "src", "main", "java", "com", "irondonkey", "nvidiator")

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


def read(name):
	# A file that does not exist yet reads as empty, so an old tree fails the checks below
	# instead of stopping at the first missing file.
	path = os.path.join(JAVA, name)
	if not os.path.exists(path):
		return ""
	return open(path, encoding="utf-8").read()


menu = read("NvdaMenu.java")
activity = read("NvdaMenuActivity.java")
service = read("NvidiatorService.java")
gestures = read("GestureMap.java")
input_gestures = read("InputGesturesActivity.java")

# One definition of the menu, and two hosts for it.
check("NvdaMenu exists", "final class NvdaMenu" in menu, True)
check("it declares the host interface", "interface Host" in menu, True)
check("it holds the menu pages", 'case "preferences":' in menu and 'case "exit":' in menu, True)
check("the activity is a host", "implements NvdaMenu.Host" in activity, True)
check("the activity no longer builds the menu itself", 'case "preferences":' in activity, False)
check("the service is a host", "new NvdaMenu.Host()" in service, True)

# The overlay is the path over other apps, not a 700 ms guess.
openmenu = service[service.index("void openMenu()"):] if "void openMenu()" in service else ""
end = openmenu.find("private boolean nvidiatorInFront()")
openmenu = openmenu[:end] if end >= 0 else openmenu[:4000]
check("openMenu asks whether Nvidiator is in front", "nvidiatorInFront()" in openmenu, True)
check("over other apps it draws the menu itself", "showOverlayMenu()" in openmenu, True)
check("it no longer announces a fallback menu", "menu_overlay_fallback" in openmenu, False)
check("the second menu is gone", "ovlRow" in service, False)
check("the old race is gone", "NvdaMenuActivity.live.get() != null" in service, False)

# A menu that was killed by the ROM must not suppress the fallback.
check("showing() checks isFinishing", "isFinishing()" in activity, True)
check("showing() checks isDestroyed", "isDestroyed()" in activity, True)

# The gesture set is honest about the phone it runs on.
check("GestureMap knows the API level", "static int apiLevel" in gestures, True)
check("it can say whether a gesture exists", "public static boolean available(String gesture)" in gestures, True)
check("gesturesFor skips gestures this phone cannot send", "if (!available(g[0])) continue;" in gestures, True)
check("Input gestures skips them too", "if (!GestureMap.available(g[0])) continue;" in input_gestures, True)
check("the service sets the API level", "GestureMap.apiLevel = Build.VERSION.SDK_INT;" in service, True)

# Two of the three default menu gestures are API 30, so on Android 10 the menu hangs on one.
m = re.search(r'DEFAULTS\.put\("swipeDownRight", "menu"\)', gestures)
check("swipeDownRight is a default menu gesture", m is not None, True)
check("2fingerDoubleTap is still offered where it exists", 'DEFAULTS.put("2fingerDoubleTap", "menu")' in gestures, True)

# Scan for problems lived only in the removed fallback menu, so it must be reachable another way.
check("healthScan is a bindable command", '"healthScan"' in gestures, True)
check("the menu keeps a Scan for problems entry", "scanForProblems()" in menu, True)
check("the service exposes it", "void scanForProblems()" in service, True)

print("%d failed" % fails)
sys.exit(1 if fails else 0)
