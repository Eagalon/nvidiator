"""The guard that tells a person the reader has been switched off is wired the way it is designed.

Run with Python 3:  python3 tests/test_reader_guard.py

The drop of 28 and 29 December 2026 left the reader off with the app's process alive, and the person
in that state has no speech and nothing to read. The guard is four pieces and each one has to be in
the right place, because a piece in the wrong place is either a notice nobody sees or - worse - a
notice telling somebody to turn the reader back on after they turned it off themselves.

What is checked here, from the files rather than from a device:
  - the wanted flag is set when the accessibility service connects;
  - it is cleared on every way the app turns the reader off on purpose: the Exit item, the
    volume-key exit (both go through exitScreenReader), and the speech safety net;
  - the watch lives in the application object, so it survives the service being taken away;
  - the way back is the accessibility settings screen, because an app cannot enable its own
    accessibility service;
  - the notice is spoken as well as posted, since the person it is for cannot read it;
  - the preference that turns the notice off exists, defaults to on, and is on the Settings screen;
  - a person who turned the reader off in the system's own Settings screen is not told to turn it
    back on. The app cannot ask which window is in front once its service has gone - that needs a
    usage-access permission it does not hold - so the service remembers the last window it saw, and
    the guard stays quiet when that window was the system Settings.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
SRC = os.path.join(ROOT, "src", "main", "java", "com", "irondonkey", "nvidiator")

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


def checkTrue(label, value):
	check(label, bool(value), True)


def read(path):
	return open(path, encoding="utf-8").read()


service = read(os.path.join(SRC, "NvidiatorService.java"))
app = read(os.path.join(SRC, "NvidiatorApp.java"))
watch = read(os.path.join(SRC, "ReaderWatch.java"))
notice = read(os.path.join(SRC, "ReaderNotice.java"))
guard = read(os.path.join(SRC, "ReaderGuard.java"))
prefs = read(os.path.join(SRC, "Prefs.java"))
settings = read(os.path.join(SRC, "SettingsActivity.java"))
strings = read(os.path.join(ROOT, "src", "main", "res", "values", "strings.xml"))
manifest = read(os.path.join(ROOT, "src", "main", "AndroidManifest.xml"))
runner = read(os.path.join(ROOT, "tests", "java", "run.sh"))

# --- the wanted flag ------------------------------------------------------------------------------

checkTrue("the reader is wanted from the moment its service connects",
	re.search(r"onServiceConnected\(\) \{.*?ReaderWatch\.wantOn\(this\)", service, re.S) is not None)
# Both ways a person exits - the menu item and NVDA+Q twice - go through exitScreenReader, so one
# call there covers them; the assertion is on that method rather than on the call sites.
checkTrue("turning it off from inside the app clears it",
	re.search(r"public void exitScreenReader\(boolean switchToTalkBack\) \{.*?ReaderWatch\.wantOff\(this\)",
		service, re.S) is not None)
checkTrue("and so does the speech net taking the reader away",
	re.search(r"private void speechNetCheck\(\) \{.*?ReaderWatch\.wantOff\(this\)", service, re.S) is not None)
checkTrue("the wanted flag is a preference of its own", 'READER_WANTED' in prefs)

# --- where the watch lives ------------------------------------------------------------------------

checkTrue("the watch starts in the application object, not the service",
	"ReaderWatch.start(this)" in app)
checkTrue("which is what survives the service being destroyed",
	"lives in the application object" in watch)
checkTrue("it asks the platform whether the service is still enabled",
	"getEnabledAccessibilityServiceList" in watch)
# Two sources, and either one saying yes is enough: a notice that fires while the reader works is
# worse than one that waits.
checkTrue("and checks the secure setting as well", "ENABLED_ACCESSIBILITY_SERVICES" in watch)
checkTrue("it does not decide on its own: the rule is in ReaderGuard",
	"ReaderGuard.decide(" in watch and "static Step decide(" in guard)

# --- the way back ---------------------------------------------------------------------------------

checkTrue("the notice opens the accessibility settings screen",
	"Settings.ACTION_ACCESSIBILITY_SETTINGS" in notice)
checkTrue("and says in so many words that an app cannot switch itself back on",
	"no way to enable its own" in notice)
checkTrue("the action is named in the strings", 'name="reader_gone_action"' in strings)

# --- what the person actually gets ----------------------------------------------------------------

checkTrue("it is spoken, not only posted", "ReaderNotice.speak(" in watch and "TextToSpeech" in notice)
checkTrue("and it says so when notifications are not permitted",
	"POST_NOTIFICATIONS" in notice and "the spoken sentence is the only notice" in notice)
checkTrue("the channel is its own, so it can be silenced alone", 'CHANNEL = "reader"' in notice)
checkTrue("it has sound and vibration, because the person cannot see it", "enableVibration(true)" in notice)
checkTrue("it is taken away once the reader is back", "ReaderNotice.clear(" in watch)

# The sentence is the notice for someone who cannot see one - unless the engine is slow, cold or
# missing, which is exactly the state the reader was just in. Then it has to be felt instead.
checkTrue("there is a pattern for when the speech engine does not answer",
	"vibratePattern(" in notice)
checkTrue("the phone may vibrate at all", "android.permission.VIBRATE" in manifest)
pattern = re.search(r"NO_SPEECH_PATTERN = \{([^}]*)\}", notice)
checkTrue("the pattern is a pattern, not one buzz",
	pattern is not None and len(pattern.group(1).split(",")) >= 6)
checkTrue("it waits two seconds for the sentence before using it",
	"SPEECH_GRACE_MS = 2000" in notice)
checkTrue("and it is not used when the sentence did start",
	"if (!spoken[0])" in notice)
checkTrue("an engine that refuses starts the pattern at once",
	"the speech engine would not start, so the pattern is felt instead" in notice)
checkTrue("it works on both sides of the vibrator API",
	"VibratorManager" in notice and "VIBRATOR_SERVICE" in notice)
checkTrue("the spoken sentence says what happened and where to go",
	'name="reader_gone_spoken"' in strings and "Accessibility settings" in strings)

# --- telling a person who turned it off from the platform taking it away ---------------------------

# The last window is remembered by the service, before it handles the event, because after the
# platform unbinds the service there is no way left to ask what is in front.
checkTrue("the service remembers the window it last saw",
	re.search(r"public void onAccessibilityEvent\(AccessibilityEvent e\) \{\s*try \{\s*(//[^\n]*\n\s*)*"
		r"try \{ ReaderWatch\.noteForeground\(e\.getPackageName\(\)\);", service) is not None)
checkTrue("and remembers it before it handles the event",
	service.index("ReaderWatch.noteForeground(e.getPackageName())") <
	service.index("handleEvent(e);", service.index("public void onAccessibilityEvent")))
checkTrue("only a package name is kept, nothing about the content",
	"static void noteForeground(CharSequence pkg)" in watch)
checkTrue("the watch asks the rule whether that window was the system Settings",
	"ReaderGuard.looksLikeSystemSettings(lastForeground" in watch)
# Settings is recognised by being a system app, not by its name: every vendor renames it.
checkTrue("the rule takes the system flag as an argument and refuses without it",
	"looksLikeSystemSettings(String pkg, boolean systemApp)" in guard and
	"!systemApp) return false" in guard)
checkTrue("and the flag is the platform's own, asked of the package manager",
	"FLAG_SYSTEM" in watch and "getPackageManager().getApplicationInfo(pkg, 0)" in watch)
checkTrue("a quiet decision is logged, so it can be told from a guard that did not run",
	"quiet, the last screen in front was the system Settings" in watch)

# --- the setting that turns it off -----------------------------------------------------------------

checkTrue("there is a preference for it", "READER_GUARD" in prefs)
checkTrue("it is on the Settings screen", "Prefs.READER_GUARD" in settings)
checkTrue("and it defaults to on", re.search(r'READER_GUARD, true', settings) is not None)
checkTrue("its label is a string", 'name="reader_guard_label"' in strings)

# --- the rule is tested without a device ----------------------------------------------------------

checkTrue("the rule is compiled by the JVM tests", "ReaderGuard.java" in runner)

# --- and proved on a device ------------------------------------------------------------------------

emulator_runner = read(os.path.join(ROOT, "tools", "emulator-run-checks.sh"))
guard_check = read(os.path.join(ROOT, "tools", "emulator-reader-guard-check.sh"))
checkTrue("the guard has a check of its own on the emulator list",
	"emulator-reader-guard-check.sh" in emulator_runner)
checkTrue("which is given time to wait for the guard twice",
	"emulator-reader-guard-check.sh) echo 420" in emulator_runner)
checkTrue("it takes the reader away the way the platform does, not through the app",
	"settings delete secure enabled_accessibility_services" in guard_check)
checkTrue("and proves the spoken sentence", "spoke the notice" in guard_check)
checkTrue("and proves the pattern when the engine is gone", "felt the pattern" in guard_check)
checkTrue("it puts the engine back however it ends", "trap restore EXIT" in guard_check)

print()
print("%d failed" % fails)
sys.exit(0 if fails == 0 else 1)
