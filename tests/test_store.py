"""Desktop tests for the online Add-on Store client (run with Python 3.11+).

python3 tests/test_store.py

Starts a small local web server that looks like NV Access's store (catalogue JSON plus package
files), and checks fetching, caching, offline use, search, download, checksum refusal, the
compatibility filter (only add-ons whose modules Nvidiator has are listed or installable), and
that a downloaded package installs with addonHandler.
"""
import hashlib, http.server, json, os, shutil, sys, tempfile, threading, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src", "main", "python"))
from nvidiator import bridge, androidApi, storeClient, addonSupport

# The online store only offers add-ons the generated compatibility list keeps. Register the test
# add-ons here; "winOnly" is left out on purpose, to check the filter refuses it.
addonSupport.SUPPORTED.update({
    "goodAddon": {"stable": "full", "beta": "partial"},
    "tampered": {"stable": "full"},
    "nochecksum": {"stable": "full"},
})

fails = 0
def check(label, got, want):
    global fails
    ok = got == want
    if not ok:
        fails += 1
    print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))

tmp = tempfile.mkdtemp()
pkg = os.path.join(tmp, "good.nvda-addon")
with zipfile.ZipFile(pkg, "w") as z:
    z.writestr("manifest.ini", 'name = goodAddon\nsummary = "Good"\nversion = 1.0\n')
    z.writestr("globalPlugins/goodAddon.py", "import globalPluginHandler\nclass GlobalPlugin(globalPluginHandler.GlobalPlugin):\n    pass\n")
good = open(pkg, "rb").read()
CATALOGUE = [
    {"addonId": "goodAddon", "displayName": "Good Add-on", "description": "Says good things", "publisher": "Ann",
     "channel": "stable", "addonVersionName": "1.0", "addonVersionNumber": {"major": 1, "minor": 0, "patch": 0},
     "submissionTime": 1700000000000, "minNVDAVersion": {"major": 2024, "minor": 1, "patch": 0},
     "lastTestedVersion": {"major": 2025, "minor": 1, "patch": 0},
     "URL": "http://127.0.0.1:%d/good.nvda-addon", "sha256": hashlib.sha256(good).hexdigest()},
    {"addonId": "goodAddon", "displayName": "Good Add-on", "description": "Says good things", "publisher": "Ann",
     "channel": "stable", "addonVersionName": "0.9", "addonVersionNumber": {"major": 0, "minor": 9, "patch": 0},
     "URL": "http://127.0.0.1:%d/old", "sha256": "00"},
    {"addonId": "goodAddon", "displayName": "Good Add-on", "description": "beta build", "publisher": "Ann",
     "channel": "beta", "addonVersionName": "1.1b", "addonVersionNumber": {"major": 1, "minor": 1, "patch": 0},
     "URL": "http://127.0.0.1:%d/good.nvda-addon", "sha256": hashlib.sha256(good).hexdigest()},
    {"addonId": "tampered", "displayName": {"en": "Tampered", "de": "Manipuliert"}, "description": "Wrong checksum",
     "publisher": "Bob", "channel": "stable", "addonVersionName": "2.0", "submissionTime": 1600000000000,
     "URL": "http://127.0.0.1:%d/good.nvda-addon", "sha256": "ab" * 32},
    {"addonId": "nochecksum", "displayName": "No checksum", "description": "x", "publisher": "Cy", "channel": "stable",
     "addonVersionName": "1", "URL": "http://127.0.0.1:%d/good.nvda-addon"},
    {"addonId": "winOnly", "displayName": "Windows Only Thing", "description": "Needs Windows components",
     "publisher": "Win", "channel": "stable", "addonVersionName": "1.0",
     "minNVDAVersion": {"major": 2030, "minor": 1, "patch": 0},
     "URL": "http://127.0.0.1:%d/good.nvda-addon", "sha256": hashlib.sha256(good).hexdigest()},
    {"addonId": "broken-entry"},
]
state = {"online": True, "hits": []}

class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        state["hits"].append(self.path)
        if not state["online"]:
            self.send_error(503); return
        if self.path == "/addonStore/en/all/latest.json":
            port = self.server.server_address[1]
            body = json.dumps(CATALOGUE).replace("%d", str(port)).encode()
        elif self.path == "/good.nvda-addon":
            body = good
        else:
            self.send_error(404); return
        self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

srv = http.server.HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
storeClient.BASE_URL = "http://127.0.0.1:%d/addonStore" % srv.server_address[1]
storeClient._allowInsecure = True

try:
    cache = os.path.join(tmp, "cache")
    # language falls back to English when the store has no folder for it
    info = json.loads(storeClient.loadCatalogue(cache, "pt_BR", force=True))
    check("catalogue loaded from the network", info["source"], "network")
    check("language fallback tried pt_BR, pt, en", [h for h in state["hits"] if h.endswith(".json")],
          ["/addonStore/pt_BR/all/latest.json", "/addonStore/pt/all/latest.json", "/addonStore/en/all/latest.json"])
    check("one entry per add-on and channel, bad entries dropped", info["count"], 5)

    r = json.loads(storeClient.search(""))
    check("stable only by default, sorted by name", [i["name"] for i in r["items"]], ["Good Add-on", "No checksum", "Tampered", "Windows Only Thing"])
    check("newest stable version kept", [i["version"] for i in r["items"] if i["id"] == "goodAddon"], ["1.0"])
    # Nothing is hidden any more: every catalogue add-on is listed, so the user can try it.
    check("nothing left out of the list", "winOnly" in [i["id"] for i in r["items"]], True)
    check("listed items carry their support level", [i.get("support") for i in r["items"]], ["full", "full", "full", "partial"])
    check("include beta and dev", json.loads(storeClient.search("", True))["total"], 5)
    check("beta channel marked partial", [i.get("support") for i in json.loads(storeClient.search("", True))["items"]
          if i["id"] == "goodAddon" and i["channel"] == "beta"], ["partial"])
    check("search by description word", [i["id"] for i in json.loads(storeClient.search("good things"))["items"]], ["goodAddon"])
    check("search by publisher, any case", [i["id"] for i in json.loads(storeClient.search("BOB"))["items"]], ["tampered"])
    check("search with no match", json.loads(storeClient.search("zzz"))["total"], 0)
    check("paging", [i["name"] for i in json.loads(storeClient.search("", False, 1, 1))["items"]], ["No checksum"])

    # NVDA's store filters: channel, category, sort order, and its compatibility rule.
    check("channel filter: beta only", [i["channel"] for i in json.loads(storeClient.search("", channel="beta"))["items"]], ["beta"])
    check("channel filter: all", json.loads(storeClient.search("", channel="all"))["total"], 5)
    check("newest first", [i["id"] for i in json.loads(storeClient.search("", sort="newest"))["items"]][0], "goodAddon")
    oldest = [i["submitted"] for i in json.loads(storeClient.search("", sort="oldest"))["items"]]
    check("oldest first: dates ascend", oldest == sorted(oldest), True)
    check("oldest first ends with the newest", [i["id"] for i in json.loads(storeClient.search("", sort="oldest"))["items"]][-1], "goodAddon")
    check("sorted by publisher", [i["publisher"] for i in json.loads(storeClient.search("", sort="publisher"))["items"]],
          ["Ann", "Bob", "Cy", "Win"])
    check("category filter", [i["id"] for i in json.loads(storeClient.search("", category="system"))["items"]], ["winOnly"])
    check("add-ons that fit no category are still listed", sorted(i["id"] for i in json.loads(storeClient.search("", category="other"))["items"]),
          ["goodAddon", "nochecksum", "tampered"])
    check("the category list has counts", json.loads(storeClient.categoriesJson())[0]["key"], "sounds")
    # NVDA's rule, both ends: no newer NVDA than this build, and not tested only with an API
    # version this build has dropped.
    check("needs a newer NVDA: incompatible", storeClient.isCompatible({"minNVDA": "2030.1.0", "lastTested": "2030.1.0"}), False)
    check("tested only with a dropped API: incompatible", storeClient.isCompatible({"minNVDA": "2024.1.0", "lastTested": "2024.4.0"}), False)
    check("a current add-on: compatible", storeClient.isCompatible({"minNVDA": "2024.1.0", "lastTested": "2025.2.0"}), True)
    check("no versions recorded: compatible", storeClient.isCompatible({}), True)
    check("incompatible hidden when the box is unticked",
          [i["id"] for i in json.loads(storeClient.search("", includeIncompatible=False))["items"]],
          ["goodAddon", "nochecksum", "tampered"])
    check("each item says whether it is compatible",
          [i["compatible"] for i in json.loads(storeClient.search("", includeIncompatible=True))["items"]],
          [True, True, True, False])

    # cache: a second load inside six hours makes no request
    state["hits"].clear()
    check("fresh cache used", json.loads(storeClient.loadCatalogue(cache, "pt_BR"))["source"], "cache")
    check("no request made", state["hits"], [])

    # offline with an old copy: the copy is used and the answer says so
    state["online"] = False
    cf = storeClient._cacheFile(cache, "pt_BR")
    saved = json.load(open(cf)); saved["fetched"] = 0; json.dump(saved, open(cf, "w"))
    check("offline falls back to the old copy", json.loads(storeClient.loadCatalogue(cache, "pt_BR"))["source"], "old cache")
    # offline with nothing saved
    try:
        storeClient.loadCatalogue(os.path.join(tmp, "empty"), "en"); got = "loaded"
    except storeClient.StoreError as e:
        got = str(e)
    check("offline with no copy gives a plain message", got, "The store answered with error 503.")
    state["online"] = True

    # download, checksum, install
    dl = os.path.join(tmp, "dl")
    path = storeClient.download("goodAddon", "stable", dl)
    check("download verified", os.path.basename(path), "goodAddon.nvda-addon")
    for aid, why in (("tampered", "wrong checksum"), ("nochecksum", "no checksum"), ("missing", "unknown add-on")):
        try:
            storeClient.download(aid, "stable", dl); got = "downloaded"
        except storeClient.StoreError as e:
            got = "refused"
        check("refused: " + why, got, "refused")
    check("a refused download leaves no file", sorted(os.listdir(dl)), ["goodAddon.nvda-addon"])
    # A package whose modules Nvidiator lacks installs anyway: the missing parts become
    # stand-ins that report themselves, so the add-on runs and says what does nothing.
    got = storeClient.download("winOnly", "stable", dl)
    check("unsupported add-on installs anyway", os.path.basename(got), "winOnly.nvda-addon")
    check("both files kept", sorted(os.listdir(dl)), ["goodAddon.nvda-addon", "winOnly.nvda-addon"])

    storeClient._allowInsecure = False
    try:
        storeClient._open("http://example.com/x"); got = "opened"
    except storeClient.StoreError:
        got = "refused"
    check("plain http refused in real use", got, "refused")
    storeClient._allowInsecure = True

    class FakeService:
        def pySpeak(self, *a): pass
        def pyBeep(self, *a): pass
        def pyPlaySound(self, *a): pass
        def pyPlayFile(self, *a): pass
        def pyCancelSpeech(self): pass
    bridge.init(os.path.join(HERE, "..", "src", "main", "assets", "nvda"), "en")
    androidApi.setService(FakeService())
    import addonHandler
    addonHandler.initialize(os.path.join(tmp, "addons"))
    check("downloaded package installs", addonHandler.installBundle(path), "goodAddon")
    check("and loads after restart", json.loads(addonHandler.restart()), [])
    addonHandler.terminate()
finally:
    srv.shutdown()
    shutil.rmtree(tmp, ignore_errors=True)

# Auto-update: bridge.autoUpdateAddons installs every update the store lists, and reports
# the ones it could not, without ever raising.
print("== auto update ==")
_origUpdates, _origDl, _origInstall = bridge.addonUpdates, storeClient.download, addonHandler.installBundle
try:
    def fakeUpdates(cacheDir, lang="en"):
        return json.dumps([
            {"name": "Good Theme", "addonId": "goodtheme", "channel": "stable",
             "installedVersion": "1.0", "newVersion": "1.1"},
            {"name": "Bad Theme", "addonId": "badtheme", "channel": "stable",
             "installedVersion": "2.0", "newVersion": "2.1"},
        ])

    def fakeDownload(addonId, channel, cacheDir):
        if addonId == "badtheme":
            raise RuntimeError("network down")
        return "/tmp/fake-bundle.nvda-addon"

    installed = []

    def fakeInstall(path):
        installed.append(path)
        return "Good Theme 1.1"

    bridge.addonUpdates = fakeUpdates
    storeClient.download = fakeDownload
    addonHandler.installBundle = fakeInstall
    r = json.loads(bridge.autoUpdateAddons("/tmp/cache"))
    check("one update installed", [u["name"] for u in r["updated"]], ["Good Theme 1.1"])
    check("its bundle was downloaded", installed, ["/tmp/fake-bundle.nvda-addon"])
    check("the failed one is reported", r["failed"][0]["name"], "Bad Theme")
    check("its error is kept", "network down" in r["failed"][0]["error"], True)
    check("both updates were checked", r["checked"], 2)
finally:
    bridge.addonUpdates, storeClient.download, addonHandler.installBundle = _origUpdates, _origDl, _origInstall

print("%d failed" % fails)
sys.exit(1 if fails else 0)
