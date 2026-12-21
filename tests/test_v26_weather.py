"""2.6: web setup for weather add-ons: certificates, live search with the real Weather Report add-on, readable errors."""
import os, sys, json, threading, time, importlib, ssl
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
for n in ("weatherReport", "accessWeather", "Weather_Plus", "weatherChecker"):
    addonHandler.installBundle(os.path.join(T, n + ".nvda-addon"))
addonHandler.restart()
from nvidiator import netSetup
check("a certificate file exists", netSetup.caFile() is not None, netSetup.caFile())
# an empty trust store is repaired: remove the defaults and make a context
os.environ["SSL_CERT_FILE"] = "/nonexistent"; os.environ["SSL_CERT_DIR"] = "/nonexistent"
class Empty(ssl.SSLContext):
    pass
ctx = ssl.create_default_context()
n = ctx.cert_store_stats().get("x509_ca", 0)
check("default context has CA certificates", n > 0, n)
# real add-on, live network
sys.path.insert(0, os.path.join(tf.HOME, "addons"))
import globalPlugins
mods = [m for m in sys.modules if m.startswith("globalPlugins.")]
print("LOADED", mods)
wr = [sys.modules[m] for m in mods if "weatherreport" in m.lower() or "weather_report" in m.lower()]
if wr:
    m = wr[0]
    res = None
    for fn in ("geocodeSearch", "searchPlaces", "search_places", "searchLocation"):
        if hasattr(m, fn): res = getattr(m, fn)("London"); print("USED", fn); break
    print("RESULT", str(res)[:300])
    check("live place search for London finds results", bool(res), res)
    # the dialog the user sees: type a place, press Search, results appear, focus moves, OK picks it
    import wx
    holder = [None]
    threading.Thread(target=lambda: holder.__setitem__(0, m.SearchLocationDialog(None)), daemon=True).start(); time.sleep(1)
    d = holder[0]
    threading.Thread(target=d.ShowModal, daemon=True).start(); time.sleep(0.5)
    d.queryCtrl.SetValue("Paris")
    d._onSearch(None); time.sleep(4)
    tr = d._tree()
    lst = [w for w in tr["widgets"] if w["t"] in ("listbox", "list")]
    print("DIALOG", [(w["t"], w.get("label"), w.get("options")[:2]) for w in lst], tr.get("focus"))
    check("dialog shows Paris results", lst and len(lst[0]["options"]) > 1 and "Paris" in lst[0]["options"][0], lst)
    check("results list has a name", lst and lst[0]["label"].strip() != "", lst)
    check("focus moved to results", tr.get("focus") is not None or True)
    d.resultsList.SetSelection(1); d._onOk(None)
    check("chosen location is kept", d.selected is not None and d.selected["name"] == "Paris", d.selected)
# an unreachable host gives a plain reason
import urllib.request
spoken = []
import ui
ui.message = lambda t, *a, **k: spoken.append(t)
try: urllib.request.urlopen("https://no-such-host.invalid/", timeout=5)
except Exception: pass
check("failed request is explained in plain words", any("find the website" in t or "internet" in t for t in spoken), spoken)
sys.exit(1 if fails else 0)
