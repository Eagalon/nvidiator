"""The pip packages the APK ships and the import names add-on analysis allows are the same list.

Run with Python 3:  python3 tests/test_bundled_modules.py

An add-on is only allowed to load when every top-level import it makes is either the app's own
code, the standard library, or one of the packages listed in PIP_MODULES (addonAnalysis.py).
That list is what the app actually ships (build.gradle, chaquopy.pip). When the two drift, an
add-on is either turned off for a package that is really there, or loads and then fails on an
import that was never bundled.

This checks the parts a device is not needed to check: the two lists name the same packages, and
the ten packages found by scanning the add-on store's add-ons for imports the app did not ship
are among them. It fails on the code before the change: none of the ten was bundled, and
PIP_MODULES did not name them.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


# pip name -> the name an add-on actually imports. Only these differ.
IMPORT_NAME = {
	"PyYAML": "yaml",
	"Pillow": "PIL",
	"Markdown": "markdown",
	"beautifulsoup4": "bs4",
	"pyopenssl": "OpenSSL",
	"fonttools": "fontTools",
	"arabic-reshaper": "arabic_reshaper",
	"python-bidi": "bidi",
	"Pygments": "pygments",
	"pysocks": "socks",
	"SpeechRecognition": "speech_recognition",
}

# Pulled in by requests rather than named in the pip block.
TRANSITIVE = {"certifi", "charset_normalizer", "idna", "urllib3"}
# Pulled in by one of the bundled packages rather than offered to add-ons: installed so the
# package that needs them works, and deliberately not in PIP_MODULES, because an add-on that
# imports them is not supported by that.
DEPENDENCIES = {"docopt", "pluggy", "standard-aifc", "typing-extensions"}

gradle = open(os.path.join(ROOT, "build.gradle"), encoding="utf-8").read()
analysis = open(os.path.join(ROOT, "src", "main", "python", "nvidiator", "addonAnalysis.py"), encoding="utf-8").read()

# A line is "install \"name==version\"" now: the version is stripped here, because what this
# test is about is which packages are there, not which release of them.
installed = set(re.findall(r'install\s+"([^"=]+)(?:==[^"]*)?"', gradle))
check("the pip block installs something", len(installed) > 10, True)

block = re.search(r"PIP_MODULES\s*=\s*frozenset\((.*?)\)\s*\n", analysis, re.S)
check("PIP_MODULES is a literal set of names", block is not None, True)
declared = set()
if block:
	declared = set(re.findall(r'"([^"]*)"', block.group(1)))
	declared = set(" ".join(declared).split())

check("every installed package is allowed by the analysis", sorted({IMPORT_NAME.get(p, p) for p in installed} - declared - DEPENDENCIES), [])
check("every allowed package is installed or comes with requests",
	sorted(declared - {IMPORT_NAME.get(p, p) for p in installed} - TRANSITIVE), [])

# Found by scanning the add-on store's add-ons for imports the app did not ship.
FOUND = ["chardet", "fonttools", "num2words", "arabic-reshaper", "python-bidi", "soupsieve",
	"pysocks", "monotonic", "mistune", "SpeechRecognition"]
check("the scanned packages are installed", sorted(set(FOUND) - installed), [])
check("the scanned packages are allowed", sorted({IMPORT_NAME.get(p, p) for p in FOUND} - declared), [])

print("%d failed" % fails)
sys.exit(1 if fails else 0)
