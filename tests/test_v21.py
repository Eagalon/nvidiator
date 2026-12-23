"""2.1 checks on a computer: every add-on in TARGETS is installed, reloaded three times (the
Tools menu must not grow), its settings panels are opened twice (one window only), and the
result says which add-ons load. Prints a JSON line VERIFIED=[...] at the end.

ADDON_TARGETS=/tmp/targets python3 tests/test_v21.py
"""
import json, os, sys, glob, time, importlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ADDON_TARGETS", "/tmp/targets")
import test_fleet as tf

TARGETS = os.environ["ADDON_TARGETS"]
fails = 0


def check(label, ok, extra=""):
    global fails
    if not ok:
        fails += 1
    print(("PASS " if ok else "FAIL ") + label + ("" if ok else "  " + str(extra)))


def main():
    tf.fresh()
    androidApi, screen = tf.setup()
    androidApi.setService(screen)
    import addonHandler, gui, wx
    from nvidiator import bridge
    addonHandler.initialize(os.path.join(tf.HOME, "addons"))
    names = sorted(glob.glob(os.path.join(TARGETS, "*.nvda-addon")))
    installed = {}
    for p in names:
        try:
            installed[os.path.basename(p)[:-11]] = addonHandler.installBundle(p)
        except Exception as e:
            print("install error", p, e)
    counts = []
    for n in range(3):
        addonHandler.restart()
        counts.append(len(gui.toolsMenuItems()))
        labels = [r["label"] for r in gui.toolsMenuItems()]
        check("reload %d: Tools menu has no duplicate labels" % (n + 1), len(labels) == len(set(labels)), labels)
    check("Tools menu size is the same after every reload", len(set(counts)) == 1, counts)
    running = set(addonHandler._running.keys())
    failed = {}
    try:
        for a in json.loads(addonHandler.listAddons()):
            if a["status"] == "failed":
                failed[a["name"]] = a["failure"]
    except Exception as e:
        print("list error", e)
    print("RUNNING", len(running), sorted(running))
    print("FAILED", json.dumps(failed)[:1500])
    panels = json.loads(bridge.addonSettingsPanels())
    print("PANELS", [p["title"] for p in panels])
    titles = [p["title"] for p in panels]
    check("no panel title twice", len(titles) == len(set(titles)), titles)
    openOk = []
    for p in panels:
        forms = []
        screen.pyShowForm = lambda payload, f=forms: f.append(json.loads(payload))
        r1 = json.loads(bridge.showAddonSettingsPanel(p["id"]))
        r2 = json.loads(bridge.showAddonSettingsPanel(p["id"]))
        ok = r1.get("ok") and r2.get("ok") and len(forms) >= 2 and len({f["token"] for f in forms}) == 1 and forms[0]["widgets"] is not None
        check("panel '%s' opens, second tap re-uses the same window" % p["title"], ok, (r1, r2, [f.get("token") for f in forms]))
        if ok:
            openOk.append(p["title"])
        # close it
        for t in list(wx._forms):
            try:
                wx._forms[t].DestroyLater()
            except Exception:
                pass
    print("VERIFIED_RUNNING=" + json.dumps(sorted(running)))
    print("VERIFIED_PANELS=" + json.dumps(openOk))
    print("FAILS", fails)
    return fails


sys.exit(main())
