"""2.6: Wiki Fusion with the real add-on: results are on screen, labelled, focused, selectable, openable."""
import os, sys, json, threading, time, importlib
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import test_fleet as tf
fails = 0
def check(l, ok, extra=""):
    global fails
    fails += (not ok); print(("PASS " if ok else "FAIL ") + l + ("" if ok else "  " + str(extra)))
tf.fresh(); androidApi, screen = tf.setup(); androidApi.setService(screen)
import addonHandler, wx
addonHandler.initialize(os.path.join(tf.HOME, "addons"))
addonHandler.installBundle(os.path.join(os.environ.get("ADDON_TARGETS", "/tmp/targets"), "wikiFusion.nvda-addon"))
addonHandler.restart()
wf = importlib.import_module("globalPlugins.wikiFusion")
# the network answers are faked so the test is steady; the add-on's own search code runs
def fakeJson(url, params=None, timeout=10):
    if "wiktionary" in url: return ["q", ["tiger", "tiger lily"], [], []]
    return ["q", ["Tiger", "Tiger Woods", "Tigers (band)"], [], []]
wf._httpGetJson = fakeJson
wf._opensearch = lambda q: ["tiger", "tiger lily"]
wf._wpOpensearch = lambda q: ["Tiger", "Tiger Woods"]
loaded = []
orig = wf.WikiFusionDialog._loadItem
def li(self, data, *a, **k):
    loaded.append(data.get("title")); self.article.SetValue("Article of " + str(data.get("title")))
wf.WikiFusionDialog._loadItem = li
dlg = [None]
def build(): dlg[0] = wf.WikiFusionDialog(None)
threading.Thread(target=build, daemon=True).start(); time.sleep(1)
d = dlg[0]
threading.Thread(target=d.ShowModal, daemon=True).start(); time.sleep(0.5)
pushes = []
orig_push = d._push
def sp():
    pushes.append(d._tree()); return orig_push()
d._push = sp
d.query.SetValue("tiger")
threading.Thread(target=lambda: d.onSearch(None), daemon=True).start(); time.sleep(3)
tree = d._tree()
ti = [i for i, w in enumerate(tree["widgets"]) if w["t"] == "tree"][0]
spec = tree["widgets"][ti]
print("ROWS", spec["options"]); print("LABEL", spec["label"]); print("VALUE", spec["value"], "FOCUS", tree.get("focus"), "ti", ti)
check("results rows exist", len(spec["options"]) >= 4, spec["options"])
check("no hidden root row", not any(r.strip() == "root" or r.strip().startswith("▾ root") for r in spec["options"]), spec["options"][:2])
check("tree has a name", spec["label"].strip() != "", spec["label"])
check("rows read in words, no symbols", all("▾" not in r and "▸" not in r for r in spec["options"]), spec["options"][:3])
check("a result is selected", spec["value"] >= 0, spec["value"])
check("focus moves to the results", any(p.get("focus") == ti for p in pushes) or tree.get("focus") == ti, [p.get("focus") for p in pushes][-5:])
# activate a leaf row
leaf = [i for i, r in enumerate(spec["options"]) if "Tiger Woods" in r][0]
wx._formAction(d._token, json.dumps({"kind": "tree", "i": ti, "item": spec["ids"][leaf]}))
time.sleep(1)
check("activating a result opens the article", "Tiger Woods" in loaded, loaded)
sys.exit(1 if fails else 0)
