"""This port has its own package name, so it installs beside the original author's build.

Run with Python 3:  python3 tests/test_package_name.py

The original author's 7.5 and this port both used com.irondonkey.nvidiator, and with the same
applicationId, installing one replaces the other. The fix is a build flavour whose applicationId
differs, while the namespace stays as it is, because the namespace only names the generated R and
BuildConfig classes: every Java file's package line and the Python side's
`from com.irondonkey.nvidiator import NvdaPy` depend on it.

This checks the parts a device is not needed to check: the two ids, that the manifest's task
affinities follow the applicationId rather than a hardcoded one, and that no user-visible string
still names the old package. It fails on the code before the change: there was no flavour at all,
the affinities were literals, and the adb line in the settings text carried the old package.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
UPSTREAM = "com.irondonkey.nvidiator"

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


gradle = open(os.path.join(ROOT, "build.gradle"), encoding="utf-8").read()
manifest = open(os.path.join(ROOT, "src", "main", "AndroidManifest.xml"), encoding="utf-8").read()
strings = open(os.path.join(ROOT, "src", "main", "res", "values", "strings.xml"), encoding="utf-8").read()

# The namespace stays: the package lines in every Java file and the Python import depend on it.
check("namespace is still the upstream one", re.search(r'namespace\s*=\s*"%s"' % re.escape(UPSTREAM), gradle) is not None, True)

# A flavour carries a different applicationId. Read it rather than trusting that one exists.
flavour_ids = re.findall(r'applicationId\s*=\s*"([^"]+)"', gradle)
check("more than one applicationId is declared", len(flavour_ids) > 1, True)
others = [i for i in flavour_ids if i != UPSTREAM]
check("the port's own applicationId is declared", len(others), 1)
own = others[0] if others else ""
check("it differs from the original author's", own != UPSTREAM and own.startswith(UPSTREAM + "."), True)
check("the flavour has a dimension", re.search(r'flavorDimensions\s*\+?=\s*"', gradle) is not None, True)

# Affinities follow the applicationId. A literal one would put this app's tasks in the same
# affinity as the original author's build, which is the collision we are removing.
literal_affinities = re.findall(r'android:taskAffinity="(%s[^"]*)"' % re.escape(UPSTREAM), manifest)
check("no task affinity hardcodes the upstream package", literal_affinities, [])
check("affinities use the applicationId", manifest.count('android:taskAffinity="${applicationId}'), 8)

# Nothing a user reads may name the old package: the adb line in the TalkBack switch text is the
# one place that did, and it now takes the package as an argument.
check("the adb line takes the package as an argument",
	"pm grant %1$s android.permission.WRITE_SECURE_SETTINGS" in strings, True)
user_visible = re.findall(r'>([^<]*%s[^<]*)<' % re.escape(UPSTREAM), strings)
check("no string literal carries the upstream package", user_visible, [])

# The three call sites of that string pass the real package name, or it would read "%1$s" on
# screen, which is worse than the wrong package.
for name in ("MainActivity.java", "SettingsActivity.java"):
	src = open(os.path.join(ROOT, "src", "main", "java", "com", "irondonkey", "nvidiator", name), encoding="utf-8").read()
	uses = re.findall(r'getString\(R\.string\.talkback_switch_setup\)', src)
	check("%s passes the package name" % name, uses, [])
	if "R.string.talkback_switch_setup" in src:
		check("%s passes getPackageName()" % name, "talkback_switch_setup, getPackageName()" in src, True)

print("%d failed" % fails)
sys.exit(1 if fails else 0)
