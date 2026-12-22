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
# Deliberately not asserted: isVersionSupported() today only checks "not newer than CURRENT",
# so an add-on below BACK_COMPAT_TO still reports as supported. NVDA's own implementation
# enforces the floor as well. Tightening it changes what an add-on decides about itself, so it is
# a decision to take deliberately rather than a side effect of this test.
check("a version below the floor is currently still reported as supported",
      addonAPIVersion.isVersionSupported((addonAPIVersion.BACK_COMPAT_TO[0] - 1, 4, 0)), True)
check("the same check works from the string form",
      addonAPIVersion.isVersionSupported(buildVersion.version), True)

print("%d failed" % fails)
sys.exit(1 if fails else 0)
