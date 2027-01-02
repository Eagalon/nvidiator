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
import zipfile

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
DEPENDENCIES = {"typing-extensions"}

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

# The SpeechRecognition wheel is this repository's own build, with the parts Android cannot use cut
# out (tools/build_speechrecognition_wheel.py says which and why). Checked here because the pin alone
# would not notice the wheel being replaced, or rebuilt with the models back inside it.
WHEEL = os.path.join(ROOT, "wheels", "speechrecognition-3.11.0.post1-py3-none-any.whl")
check("the local SpeechRecognition wheel is in the tree", os.path.exists(WHEEL), True)
if os.path.exists(WHEEL):
	with zipfile.ZipFile(WHEEL) as zf:
		names = zf.namelist()
	check("it carries the module an add-on imports", "speech_recognition/__init__.py" in names, True)
	check("and no PocketSphinx models", [n for n in names if "pocketsphinx-data" in n], [])
	check("and no flac binaries", [os.path.basename(n) for n in names if os.path.basename(n).startswith("flac-")], [])
	# Chaquopy reads each RECORD row back as path, hash, size, and dies on an empty size with
	# "ValueError: invalid literal for int() with base 10: ''". pip accepts "path,," happily, so
	# only this check stands between a wheel that installs here and one that packages there.
	with zipfile.ZipFile(WHEEL) as zf:
		record = zf.read("speechrecognition-3.11.0.post1.dist-info/RECORD").decode("utf-8").splitlines()
	rows = [r for r in record if not r.endswith("/RECORD,,")]
	check("every RECORD row carries a hash and a size",
		[r for r in rows if len(r.split(",")) < 3 or not r.split(",")[1].startswith("sha256=") or not r.split(",")[2].isdigit()], [])
	check("the pin is the wheel that is in the tree",
		sorted(set(re.findall(r'install\s+"SpeechRecognition==([^"]+)"', gradle))), ["3.11.0.post1"])

# The constraints file must agree with every pinned install line. Build 7's first build died on
# "The user requested SpeechRecognition==3.11.0.post1 / The user requested (constraint)
# speechrecognition==3.11.0", because the constraint was copied from a resolved list taken before the
# local wheel existed. Nothing but this check stands between the two files disagreeing.
CONSTRAINTS = os.path.join(ROOT, "constraints.txt")
pinned = dict(re.findall(r'install\s+"([^"=]+)==([^"]+)"', gradle))
constraints = {}
if os.path.exists(CONSTRAINTS):
	for line in open(CONSTRAINTS, encoding="utf-8"):
		line = line.strip()
		if not line or line.startswith("#"):
			continue
		name, _, ver = line.partition("==")
		constraints[name.lower()] = ver
check("the constraints file is there", os.path.exists(CONSTRAINTS), True)
check("every pinned install line agrees with the constraints file",
	sorted("%s %s!=%s" % (n, v, constraints.get(n.lower())) for n, v in pinned.items()
		if constraints.get(n.lower()) != v), [])

print("%d failed" % fails)
sys.exit(1 if fails else 0)
