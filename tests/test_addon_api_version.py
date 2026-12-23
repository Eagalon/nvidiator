"""The add-on API version the app reports matches the NVDA version it actually carries.

Run with Python 3:  python3 tests/test_addon_api_version.py

Add-ons read two different numbers: buildVersion (the NVDA release whose Python modules are
bundled) and addonAPIVersion (the API version they are judged against, with a floor for what is
still compatible). NVDA keeps the two in step: the API version is the release it ships with.

This app shipped 7.4 with buildVersion 2025.3 and addonAPIVersion 2025.1, so an add-on declaring
2025.2 was judged against 2025.1 while the core reported 2025.3. The two now agree, and this test
is what keeps them agreeing: a bump to one without the other fails here rather than turning into
add-ons that install and then cannot work, or the reverse.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src", "main", "python"))

import addonAPIVersion
import buildVersion

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


core = (buildVersion.version_year, buildVersion.version_major, buildVersion.version_minor)
check("buildVersion and its version string agree",
      "%s.%s" % (buildVersion.version_year, buildVersion.version_major), buildVersion.version)
check("the add-on API version is the NVDA version the app carries", addonAPIVersion.CURRENT, core)

# The floor must be at or below the current version, or nothing is compatible.
check("BACK_COMPAT_TO is not above CURRENT",
      addonAPIVersion.BACK_COMPAT_TO <= addonAPIVersion.CURRENT, True)

# And the gate add-ons actually call has to agree with the tuple.
check("an add-on at the current API version runs",
      addonAPIVersion.isVersionSupported(addonAPIVersion.CURRENT), True)
check("an add-on at the floor runs",
      addonAPIVersion.isVersionSupported(addonAPIVersion.BACK_COMPAT_TO), True)
check("an add-on newer than this NVDA does not",
      addonAPIVersion.isVersionSupported((core[0] + 1, 1, 0)), False)
# The floor counts too, as in NVDA's addonVersionCheck. Both ends are pinned here so a
# one-ended implementation fails: before this, everything at or below CURRENT was "supported",
# which blessed add-ons written for an API version this build had already dropped.
check("an add-on below the floor does not run",
      addonAPIVersion.isVersionSupported((addonAPIVersion.BACK_COMPAT_TO[0] - 1, 4, 0)), False)
BELOW_FLOOR = (addonAPIVersion.BACK_COMPAT_TO[0], max(addonAPIVersion.BACK_COMPAT_TO[1] - 1, 0), 0)
check("one release below the floor does not run",
      addonAPIVersion.isVersionSupported(BELOW_FLOOR), False)
check("just inside the floor runs",
      addonAPIVersion.isVersionSupported(addonAPIVersion.BACK_COMPAT_TO), True)
INSIDE = (addonAPIVersion.BACK_COMPAT_TO[0], addonAPIVersion.BACK_COMPAT_TO[1] + 1, 0)
check("one release above the floor runs", addonAPIVersion.isVersionSupported(INSIDE), True)
check("the string form is checked at both ends too",
      addonAPIVersion.isVersionSupported("%d.1" % (addonAPIVersion.BACK_COMPAT_TO[0] - 1)), False)
check("nonsense is not supported", addonAPIVersion.isVersionSupported("not a version"), False)
check("the same check works from the string form",
      addonAPIVersion.isVersionSupported(buildVersion.version), True)

print("%d failed" % fails)
sys.exit(1 if fails else 0)
