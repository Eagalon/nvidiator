"""2.6: removing an add-on really deletes it; updating replaces and reloads; Don't show again persists."""
import os, sys, json, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import test_fleet as tf
fails = 0
def check(l, ok, extra=""):
    global fails
    fails += (not ok); print(("PASS " if ok else "FAIL ") + l + ("" if ok else "  " + str(extra)))
tf.fresh(); androidApi, screen = tf.setup(); androidApi.setService(screen)
import addonHandler
addonHandler.initialize(os.path.join(tf.HOME, "addons"))
T = os.environ.get("ADDON_TARGETS", "/tmp/targets")
addonHandler.installBundle(os.path.join(T, "emoticons.nvda-addon")) if os.path.exists(os.path.join(T, "emoticons.nvda-addon")) else addonHandler.installBundle(os.path.join(T, sorted(os.listdir(T))[0]))
name = sorted(addonHandler._installed)[0]
addonHandler.restart()
d = addonHandler._addonsDir
# read-only file inside, like some add-ons
ro = os.path.join(d, name, "readonly.txt"); open(ro, "w").write("x"); os.chmod(ro, 0o400)
r = json.loads(addonHandler.remove(name, True))
check("remove reports ok", r["ok"], r)
check("folder is gone", not os.path.exists(os.path.join(d, name)))
check("no longer listed", all(a["name"] != name for a in json.loads(addonHandler.listAddons())))
check("not running", name not in addonHandler._running)
check("bundled one is not installed again", addonHandler.installDefaultIfMissing(os.path.join(T, "emoticons.nvda-addon")) == "marker")
# reinstall after remove works and clears the marker
p = os.path.join(T, "emoticons.nvda-addon") if os.path.exists(os.path.join(T, "emoticons.nvda-addon")) else os.path.join(T, sorted(os.listdir(T))[0])
addonHandler.installBundle(p); check("reinstall after remove", name in addonHandler._installed)
check("reload starts it", addonHandler.reloadAddon(name) == "", addonHandler._failures.get(name))
# updates: version compare + ignore
from nvidiator import storeClient as sc
tmp = tempfile.mkdtemp(); sc.setIgnoreFile(os.path.join(tmp, "ign.json"))
sc._catalogue[:] = [{"id": name, "name": name, "summary": name, "version": "2.0", "channel": "stable", "sha256": "x", "url": ""}]
chk = lambda v: json.loads(sc.checkUpdates([{"name": name, "version": v}]))
check("older version is offered", len(chk("1.9")) == 1)
check("same version is not offered", chk("2.0") == [])
check("1.10 vs 1.9 compared as numbers", sc._isNewer("1.10", "1.9"))
check("newer installed is not offered", chk("2.1") == [])
sc.ignoreUpdate(name, "2.0")
check("Don't show again hides this version", chk("1.9") == [])
sc._catalogue[0]["version"] = "2.1"
check("a newer version asks again", len(chk("1.9")) == 1)
sc.ignoreUpdate(name, "2.1", forever=True); sc._catalogue[0]["version"] = "9.0"
check("Never hides all versions", chk("1.9") == [])
import shutil
from nvidiator import bridge
cp = os.path.join(tmp, "copy.nvda-addon"); shutil.copy(p, cp)
sc.download = lambda i, c, dest: cp
res = json.loads(bridge.updateAddon(name, "stable", tmp))
check("updateAddon installs and reloads", res["ok"] and res["running"], res)
sc.download = lambda i, c, dest: (_ for _ in ()).throw(sc.StoreError("The checksum did not match."))
res = json.loads(bridge.updateAddon(name, "stable", tmp))
check("update error is plain", (not res["ok"]) and "checksum" in res["error"], res)

# Input gestures list: Emoticons bulk groups stay hidden
em = os.path.join(T, "emoticons.nvda-addon")
if os.path.exists(em):
    addonHandler.installBundle(em); addonHandler.reloadAddon("emoticons")
    rows = json.loads(addonHandler.scriptList())
    mine = [sc for r in rows if r.get("name") == "emoticons" for sc in r["scripts"]]
    print("EMOTICON ROWS", len(mine), [x["script"] for x in mine][:8])
    check("Emoticons has commands at all", len(mine) >= 1, len(mine))
    check("Emoticons bulk groups are hidden (fewer than 12 rows)", len(mine) < 12, len(mine))
sys.exit(1 if fails else 0)
