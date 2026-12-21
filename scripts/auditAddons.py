# Nvidiator Android: the 100-add-on audit. Installs the downloaded store add-ons one by
# one, loads them all with a single restart, and reports which ones do not run and exactly
# what they are missing, so the stubs can be extended. Desktop-only tool.
# Run: python3.13 scripts/auditAddons.py <dir-with-bundles> <addons-dir> <report.json>

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src", "main", "python"))

bundleDir, addonsDir, reportPath = sys.argv[1], sys.argv[2], sys.argv[3]

from nvidiator import compat

compat.install()
compat.setAddonsDir(addonsDir)
import nvidiator.compat as _c

_c._homeDir = os.path.join(addonsDir, "_home")
os.makedirs(_c._homeDir, exist_ok=True)
import addonHandler

addonHandler.initialize(addonsDir)

bundles = sorted(f for f in os.listdir(bundleDir) if f.endswith(".nvda-addon"))
installed, installErrors = [], []
for b in bundles:
    try:
        installed.append(addonHandler.installBundle(os.path.join(bundleDir, b)))
    except Exception as e:
        installErrors.append({"bundle": b, "error": str(e)[:200]})

failures = json.loads(addonHandler.restart())
running = sorted(addonHandler._running.keys())
enabled = addonHandler._state.get("disabled", [])
failed = addonHandler._state.get("failed", {})

report = {
    "bundles": len(bundles),
    "installed": len(installed),
    "installErrors": installErrors,
    "loadFailures": failures,
    "running": len(running),
    "runningNames": running,
    "disabled": enabled,
}
with open(reportPath, "w", encoding="utf-8") as f:
    json.dump(report, f, indent=1)

# Concise gap analysis: the recurring missing pieces across all failures.
import re

from collections import Counter

gaps = Counter()
for f in failures:
    r = f.get("reason", "")
    m = re.search(r"module '([\w.]+)' has no attribute '(\w+)'", r)
    if m:
        gaps["attr %s.%s" % (m.group(1), m.group(2))] += 1
        continue
    m = re.search(r"No module named '([\w.]+)'", r)
    if m:
        gaps["module %s" % m.group(1)] += 1
        continue
    gaps[r[:110]] += 1

print("== 100-add-on audit ==")
print("bundles: %d | installed: %d | running: %d | load failures: %d | install errors: %d"
      % (len(bundles), len(installed), len(running), len(failures), len(installErrors)))
print("-- top missing pieces (count, what) --")
for what, n in gaps.most_common(30):
    print("%2d  %s" % (n, what))
print("-- failed add-ons --")
for f in failures:
    print(" * %s: %s" % (f.get("name", "?"), f.get("reason", "?")[:150]))
