"""A notification is announced with the app it came from (NVIDIATOR-24).

Run with Python 3:  python3 tests/test_notifications.py

The report, from a Samsung S23 on build 8: "When I get a notification app name isnt read" - on a
lock screen the content was spoken and the app was not. The notification handler is in the service
and needs a device to run, so what is checked here is the shape of the code that decides it: the
service resolves the package to an app label, and it speaks through NotificationSpeech, which puts
the app first. The wording itself is covered by the JVM tests in tests/java.

This is a source-level check on purpose: the old code was a bare speak() inside an Android class,
which cannot be run on a computer at all, which is how it went out without the app name for so
long. What a device still has to confirm is that the label it resolves is the one the person sees.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
JAVA = os.path.join(HERE, "..", "src", "main", "java", "com", "irondonkey", "nvidiator")

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


def read(name):
	path = os.path.join(JAVA, name)
	if not os.path.exists(path):
		return ""
	with open(path, encoding="utf-8") as handle:
		return handle.read()


service = read("NvidiatorService.java")
speech = read("NotificationSpeech.java")

check("the notification rule is its own class, so it can be tested", speech != "", True)
check("it puts the app first, then the content", '"%s: %s"' in speech or "app + \": \" + said" in speech, True)
check("a notification with no text still names the app", "if (said.isEmpty()) return app;" in speech, True)
check("an app that cannot be named says only the text", "if (app.isEmpty()) return said;" in speech, True)
check("toasts and notifications are gated in one place",
      "public static boolean shouldSpeak(boolean isToast, boolean notificationsEnabled)" in speech, True)

check("the service names the app from the event's package",
      "appLabel(e.getPackageName().toString())" in service, True)
check("and handles an event with no package", "e.getPackageName() == null" in service, True)
check("and speaks through the rule", "NotificationSpeech.announce(app, t)" in service, True)
check("it no longer speaks the bare event text",
      "else if (Prefs.notifications(this)) speak(t, false);" in service, False)
check("a notification with neither text nor app is dropped",
      "if (t.isEmpty() && app.isEmpty()) break;" in service, True)

print("%d failed" % fails)
sys.exit(1 if fails else 0)
