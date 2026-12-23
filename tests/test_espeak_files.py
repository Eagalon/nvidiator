"""The built-in voice has to be in the APK, or core mode is silent with no explanation.

Run: python3 tests/test_espeak_files.py

eSpeak NG is not vendored: tools/build_espeak_android.sh builds it and writes two things the app
cannot speak without,

  src/main/assets/espeak-ng-data.zip        the compiled voice data
  src/main/jniLibs/<abi>/libespeak-ng.so    the engine, one per ABI the APK ships

Both are gitignored, so a clean clone has neither and CI builds them before the tests run. When
they are missing nothing fails: ensureEspeakData finds no archive, the built-in synthesizer is
unavailable, and core mode and Direct Boot fall back to the phone's engine, which is exactly the
case eSpeak exists for. That is a silent fallback, and this makes it a red test instead.

The workflow's shell step already checks the two paths exist. This checks the same thing in the
place a contributor runs, and adds what a path check cannot see: that the archive really holds
the voice data at its root, and that each library is an ELF for the ABI it is filed under.

Needs the pieces tools/build_espeak_android.sh produces. To build them: sh tools/build_espeak_android.sh
(needs the NDK), or run this in CI, which builds them first.
"""
import os
import struct
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
ZIP = os.path.join(ROOT, "src", "main", "assets", "espeak-ng-data.zip")

# The ABIs the build ships. build.gradle's abiFilters and this list have to agree; the workflow
# builds exactly these two.
ABIS = {"arm64-v8a": 183, "x86_64": 62}  # ABI name -> ELF e_machine

fails = 0


def check(label, ok, extra=""):
	global fails
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ("" if ok else ": " + str(extra)))


check("the voice data archive is there", os.path.isfile(ZIP), ZIP)
if os.path.isfile(ZIP):
	try:
		with zipfile.ZipFile(ZIP) as z:
			names = z.namelist()
	except Exception as e:
		names = []
		check("the voice data archive opens", False, e)
	else:
		check("the voice data archive opens", True)
	# ensureEspeakData unpacks the archive into a folder already called espeak-ng-data, and
	# espeakBridge then looks for <parent>/espeak-ng-data/phontab, so these two sit at the root.
	check("it holds phontab at its root", "phontab" in names, names[:5])
	check("it holds phondata at its root", "phondata" in names, names[:5])
	check("it holds more than a placeholder", len(names) > 50, len(names))

for abi, machine in ABIS.items():
	so = os.path.join(ROOT, "src", "main", "jniLibs", abi, "libespeak-ng.so")
	if not os.path.isfile(so):
		check("the engine for " + abi + " is there", False, so)
		continue
	check("the engine for " + abi + " is there", True)
	with open(so, "rb") as f:
		head = f.read(20)
	check("it is an ELF file", head[:4] == b"\x7fELF", head[:4])
	if head[:4] == b"\x7fELF":
		got = struct.unpack("<H", head[18:20])[0]
		check("it is built for " + abi, got == machine, "e_machine %d, wanted %d" % (got, machine))

print("%d failed" % fails)
sys.exit(1 if fails else 0)
