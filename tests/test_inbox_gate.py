"""Nothing that lands in the NVDA folder may install itself.

Run with Python 3.11:  python3 tests/test_inbox_gate.py

The Java side of this rule cannot be run without a device, so this checks the shape of the code
that implements it: the folder scan may ask, and may not install. The decision itself
(already installed at this version, or ask) is covered by tests/java.

Before the fix, NvidiatorService.scanInbox called Addons.install directly on any .nvda-addon it
found under /sdcard/NVDA, with no confirmation, so any file dropped there became arbitrary
Python running inside a process with an accessibility service and all files access.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SERVICE = os.path.join(HERE, "..", "src", "main", "java", "com", "irondonkey", "nvidiator", "NvidiatorService.java")

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


def method_body(source, signature):
	"""The text between the braces of the method that starts with `signature`."""
	start = source.find(signature)
	if start < 0:
		return None
	open_brace = source.index("{", start)
	depth = 0
	for i in range(open_brace, len(source)):
		if source[i] == "{":
			depth += 1
		elif source[i] == "}":
			depth -= 1
			if depth == 0:
				return source[open_brace + 1:i]
	return None


src = open(SERVICE, encoding="utf-8").read()
scan = method_body(src, "private void scanInbox(") or ""

# The rule: the folder scan asks, it does not install.
check("scanInbox exists", scan != "", True)
check("scanInbox never installs", "Addons.install(" in scan, False)
check("scanInbox asks instead", "askToInstall(" in scan, True)
check("scanInbox still honours an installed package", "alreadyInstalled(" in scan, True)

# Seen is recorded only once the confirmation actually opened. It is a background activity
# start, which a service is sometimes not allowed to make; marking the file seen first meant
# that package was never mentioned again, by anything.
check("a package is marked seen only after the confirmation opened",
	"if (askToInstall(f)) nvdaInboxSeen.add(key);" in scan, True)
marks = [l.strip() for l in scan.splitlines() if "nvdaInboxSeen.add(key)" in l]
check("every 'seen' mark is guarded by the confirmation or an installed package",
	len(marks) == 2 and all(("askToInstall(f))" in l or "alreadyInstalled(f)" in l) for l in marks), True)

# The confirmation it opens is the same one the "open with" route uses.
ask = method_body(src, "private boolean askToInstall(") or ""
check("askToInstall exists", ask != "", True)
check("askToInstall says whether the confirmation opened", "return true;" in ask, True)
check("the confirmation is InstallAddonActivity", "InstallAddonActivity.class" in ask, True)
check("the file is handed over as data", "setData(" in ask, True)

# The install really is still reachable, from the activity, so this is not a dead path.
install_activity = os.path.join(HERE, "..", "src", "main", "java", "com", "irondonkey", "nvidiator", "InstallAddonActivity.java")
activity_src = open(install_activity, encoding="utf-8").read()
check("the activity still installs after the user agrees", "Addons.install(" in activity_src, True)

print("%d failed" % fails)
sys.exit(1 if fails else 0)
