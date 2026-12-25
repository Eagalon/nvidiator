"""Desktop tests for the add-on package checker (run with Python 3.11+).

python3 tests/test_analysis.py

Builds small .nvda-addon packages in memory and checks the rules the online store relies on: a
clean add-on is "full", one leaning on Windows stubs is "partial", and driver add-ons, add-ons
with nothing to run, and add-ons needing modules nobody has are "unsupported".
"""
import io, json, os, sys, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src", "main", "python"))
from nvidiator import addonAnalysis

fails = 0
def check(label, got, want):
    global fails
    ok = got == want
    if not ok:
        fails += 1
    print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))

MANIFEST = 'name = demo\nsummary = "Demo"\nversion = 1.0\n'
PLUGIN = "import globalPluginHandler\nclass GlobalPlugin(globalPluginHandler.GlobalPlugin):\n    pass\n"

def makeBundle(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return buf.getvalue()

def analyse(files):
    return addonAnalysis.analyseBytes(makeBundle(files))

# 1. a clean add-on runs as written
r = analyse({"manifest.ini": MANIFEST, "globalPlugins/demo.py": PLUGIN})
check("clean add-on is full", r["support"], "full")
check("clean add-on has no notes", r["reason"], "")

# 2. Windows parts Nvidiator only stub out: runs, but partly
r = analyse({"manifest.ini": MANIFEST,
             "globalPlugins/demo.py": "import wx, gui, globalPluginHandler\n" + PLUGIN.split("\n", 1)[1]})
check("add-on using wx and gui runs fully now", r["support"], "full")
check("wx and gui are no longer stubs", r["uses"], [])

# 3. an import nobody has turns the add-on off at load: not offered
r = analyse({"manifest.ini": MANIFEST,
             "globalPlugins/demo.py": "import someThirdPartyLib\n" + PLUGIN.split("\n", 1)[1]})
check("missing module is unsupported", r["support"], "unsupported")
check("missing module is named", r["missing"], ["someThirdPartyLib"])

# 4. the same import inside try/except only loses that feature: still offered, marked partial
r = analyse({"manifest.ini": MANIFEST,
             "globalPlugins/demo.py": "try:\n    import someThirdPartyLib\nexcept ImportError:\n    someThirdPartyLib = None\n" + PLUGIN.split("\n", 1)[1]})
check("guarded missing module is not fatal", r["support"], "partial")

# 5. an import in a function runs later, so it cannot stop the load
r = analyse({"manifest.ini": MANIFEST,
             "globalPlugins/demo.py": PLUGIN + "\ndef go():\n    import anotherMissingThing\n"})
check("function-level missing module is not fatal", r["support"], "partial")

# 6. a Windows platform test skips itself here
r = analyse({"manifest.ini": MANIFEST,
             "globalPlugins/demo.py": "import sys\nif sys.platform == 'win32':\n    import windowsOnlyThing\n" + PLUGIN.split("\n", 1)[1]})
check("platform-guarded import is not fatal", r["support"], "partial")

# 7. braille and vision drivers: their driver loads, but Android has no such output device, so
# the add-on is kept and marked partial. A synthesizer add-on is not one of these any more: it is
# listed in Preferences > Speech and runs, which is what the checker says and what this now checks.
for folder in ("brailleDisplayDrivers", "visionProviders"):
    r = analyse({"manifest.ini": MANIFEST, "globalPlugins/demo.py": PLUGIN, folder + "/driver.py": "import brailleDisplayDrivers\n"})
    check("driver add-on kept as partial: " + folder, r["support"], "partial")
r = analyse({"manifest.ini": MANIFEST, "globalPlugins/demo.py": PLUGIN,
             "synthDrivers/driver.py": "import synthDriverHandler\n"})
check("a synthesizer add-on runs fully", r["support"], "full")

# 8. nothing that runs: no global plugin
r = analyse({"manifest.ini": MANIFEST, "readme.txt": "hello"})
check("add-on with no plugin is unsupported", r["support"], "unsupported")

# 9. a plugin file that will not parse fails at load
r = analyse({"manifest.ini": MANIFEST, "globalPlugins/demo.py": "def broken(:\n"})
check("unparsable plugin is unsupported", r["support"], "unsupported")

# 10. the package's own lib/ folder counts as its own code
r = analyse({"manifest.ini": MANIFEST, "lib/helper.py": "x = 1",
             "globalPlugins/demo.py": "import helper, globalPluginHandler\n" + PLUGIN.split("\n", 1)[1]})
check("own lib module is fine", r["support"], "full")

# 11. app modules for Windows programs do nothing, but the plugin part runs
r = analyse({"manifest.ini": MANIFEST, "globalPlugins/demo.py": PLUGIN,
             "appModules/notepad.py": "import appModuleHandler\n"})
check("plugin plus app modules is partial", r["support"], "partial")

# 12. not a zip at all
r = addonAnalysis.analyseBytes(b"this is not a package")
check("garbage refused", r["support"], "unsupported")

# 13. configobj, the settings library NVDA itself uses, is vendored, so add-ons may import it
r = analyse({"manifest.ini": MANIFEST,
             "globalPlugins/demo.py": "import configobj, globalPluginHandler\n" + PLUGIN.split("\n", 1)[1]})
check("vendored configobj is fine", r["support"], "full")

# 14. TYPE_CHECKING-only imports never run on the phone
r = analyse({"manifest.ini": MANIFEST,
             "globalPlugins/demo.py": "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import someTypeOnlyModule\n" + PLUGIN.split("\n", 1)[1]})
check("TYPE_CHECKING import is not fatal", r["support"], "partial")

# 15. a bundled test suite and app modules are never imported here, so what they need says nothing
r = analyse({"manifest.ini": MANIFEST, "globalPlugins/demo.py": PLUGIN,
             "tests/test_demo.py": "import pytest, hypothesis\n",
             "appModules/word.py": "import appModuleHandler, someWindowsTool\n"})
check("bundled tests and app modules are not scanned", r["support"], "partial")
check("still noted as partial for the app modules", "app modules" in r["reason"], True)

# 13. the Java side gets JSON and never an exception
out = json.loads(addonAnalysis.analyseJson(os.path.join(HERE, "no-such-file.nvda-addon")))
check("missing file reported as unsupported", out["support"], "unsupported")

# 14. the standard library is the phone's, not the build machine's. Chaquopy's interpreter is
# Python 3.13 (build.gradle), and the list was built from Python 3.11, so an add-on that imports a
# module Python has since removed was offered as "full" and then failed to load on the phone.
REMOVED_SINCE_3_11 = ("imp", "distutils", "telnetlib", "cgi", "uu", "xdrlib", "asynchat",
                      "asyncore", "smtpd", "aifc", "nntplib", "pipes", "sunau", "crypt")
for mod in REMOVED_SINCE_3_11:
	r = analyse({"manifest.ini": MANIFEST,
	             "globalPlugins/demo.py": "import %s\n" % mod + PLUGIN.split("\n", 1)[1]})
	check("a package importing the removed %s is not offered" % mod, r["support"], "unsupported")
for mod in ("json", "sqlite3", "re", "tkinter", "audioop"):
	r = analyse({"manifest.ini": MANIFEST,
	             "globalPlugins/demo.py": "import %s\n" % mod + PLUGIN.split("\n", 1)[1]})
	check("a package importing %s is still offered" % mod, r["support"], "full")

print("%d failed" % fails)
sys.exit(1 if fails else 0)
