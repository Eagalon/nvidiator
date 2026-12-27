"""The emulator install check files nothing unless it was told to, and proves which build it ran.

Run with Python 3:  python3 tests/test_emulator_gate.py

This is the check that keeps the CI emulator from filing a ticket on every push, and it exists
because the first version did not hold: the script passed its subject, body and autosend gate to
`adb shell am start`, adb joined the arguments into one command string, the device's shell split
"Emulator install check" at its spaces, and everything after the stray word - the body and the
autosend=false gate - never arrived. The app then took the debug door's default, which was true,
and filed a real report. Seventeen probes reached the tracker before anyone noticed.

What is checked here, from the files rather than from a device:
  - every multi-word value handed to `am start` is quoted inside the argument, so the device's
	shell keeps it whole;
  - the autosend gate comes before any value that could split;
  - the debug door defaults autosend to false, so a launch that says nothing files nothing;
  - the script fails when a report went out although file_report is off;
  - the script fails when the installed versionCode is not the one the tree builds.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
SCRIPT = os.path.join(ROOT, "tools", "emulator-install-check.sh")
TRAMPOLINE = os.path.join(ROOT, "src", "debug", "java", "com", "irondonkey", "nvidiator",
	"DebugTrampoline.java")

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


def checkTrue(label, value):
	check(label, bool(value), True)


script = open(SCRIPT, encoding="utf-8").read()
trampoline = open(TRAMPOLINE, encoding="utf-8").read()

# --- the launch ---------------------------------------------------------------------------------

# The am start command, from "am start" to the first line that does not continue it.
lines = script.splitlines()
start = next(i for i, line in enumerate(lines) if "am start" in line)
command = []
for line in lines[start:]:
	command.append(line)
	if not line.rstrip().endswith("\\"):
		break
command = "\n".join(command)

checkTrue("the check starts the app by intent", "am start" in command)

# Every --es value must be one word, or quoted again for the device's shell. An unquoted two-word
# value is the bug: the device sees the first word and loses the rest of the command with it.
bad = []
for m in re.finditer(r"--es\s+(\w+)\s+(\"[^\"]*\"|'[^']*'|\S+)", command):
	key, value = m.group(1), m.group(2)
	inner = value[1:-1] if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'" else value
	if " " in inner and not (inner.startswith("'") and inner.endswith("'")):
		bad.append((key, value))
check("no multi-word value is left for the device's shell to split", bad, [])

# The gate comes first, so an argument that splits later cannot leave it behind.
gate_at = command.find("--ez autosend")
first_es = command.find("--es ")
checkTrue("the autosend gate is passed", gate_at >= 0)
checkTrue("and it comes before the values that could split", 0 <= gate_at < first_es)

# --- the door -----------------------------------------------------------------------------------

checkTrue("the debug door defaults autosend to false",
	'getBooleanExtra("autosend", false)' in trampoline)
checkTrue("and no longer defaults it to true",
	'getBooleanExtra("autosend", true)' not in trampoline)

# --- the two things the run proves about itself --------------------------------------------------

checkTrue("the check fails when a report went out with file_report off",
	"a report was filed although file_report is off" in script)
checkTrue("and it looks for the app's own record of a send",
	"files/last-report.txt" in script)

checkTrue("the check compares the installed versionCode with the build",
	"INSTALLED_CODE" in script and "BUILT_CODE" in script)
checkTrue("and fails when they differ",
	"every check below would be testing the wrong app" in script)

# --- the checks after the install check start from a closed app ----------------------------------

# The report screen stays open when nothing is filed, and `am start` then delivers the intent to it
# instead of creating the debug door, so the update and About checks silently test nothing. Each of
# them has to close the app first.
for name in ("emulator-update-check.sh", "emulator-about-check.sh"):
	text = open(os.path.join(ROOT, "tools", name), encoding="utf-8").read()
	checkTrue("%s warms the app up before starting a screen" % name, "tools/emulator-warm-up.sh" in text)

# The About screen opens without the Python core - its own line says so - so that check asks the
# warm-up to carry on. The update check is the opposite: its client is Python, so without the core
# it cannot look at anything, and carrying on does not make it cheaper, only later and about the
# wrong thing. That is what run 51747961575 did: it reported "the app did not offer the newer build
# from the feed" three minutes after the core had in fact never started.
about = open(os.path.join(ROOT, "tools", "emulator-about-check.sh"), encoding="utf-8").read()
checkTrue("the About check does not fail over the core",
	"emulator-warm-up.sh --best-effort" in about)
update = open(os.path.join(ROOT, "tools", "emulator-update-check.sh"), encoding="utf-8").read()
checkTrue("the update check fails when the core does not come up",
	"emulator-warm-up.sh --best-effort" not in update)
checkTrue("and it still warms the app up before it looks",
	"sh tools/emulator-warm-up.sh" in update)
checkTrue("it serves the debug variant by name", "'*x86_64*debug*.apk'" in update)
checkTrue("and refuses to guess if the artifact holds anything else",
	"APK_COUNT" in update and "-ne 1" in update)
checkTrue("and says which file it served", "copied from $APK" in update)

workflow = open(os.path.join(ROOT, ".github", "workflows", "android.yml"), encoding="utf-8").read()
# The checks are listed in tools/emulator-run-checks.sh now, not in the workflow: it runs each one
# under its own timeout, so the list, the order and the bound live together.
runner = open(os.path.join(ROOT, "tools", "emulator-run-checks.sh"), encoding="utf-8").read()
checkTrue("the job runs the checks through the bounded runner",
	"script: sh tools/emulator-run-checks.sh" in workflow)
# The order that matters is the list the runner works through, not the file as a whole: the limits
# are named in a case statement above it, in no particular order.
order = runner[runner.index('checks="tools/emulator-install-check.sh'):]
checkTrue("the About check runs before the update check, which loads the emulator",
	order.index("emulator-about-check.sh") < order.index("emulator-update-check.sh"))
# A crash that leaves nothing behind is a bug nobody can find. The harness crashes the app on
# purpose and reads the file the handler wrote, and its result has to fail the job like the other
# checks do.
checkTrue("the emulator crashes the app on purpose and checks what it left",
	"emulator-crash-check.sh" in runner)
checkTrue("and a check that did not pass fails the run",
	'if [ -n "$failed" ]' in runner and "exit 1" in runner)

# A signed run builds both variants, so the artifact holds a release APK and a debug one. What
# reaches a release must be decided by the artifact rather than by the order of the steps: the
# publish job keeps only the APKs the channel's own keystore signed, and uploads from that set.
checkTrue("the publish job proves each APK with the channel key",
	"tools/apk_certificate.py" in workflow)
checkTrue("and publishes only the APKs it proved",
	"gh release create \"$TAG\" signed/*.apk" in workflow)
checkTrue("and refuses when none of them carry it",
	"none of these APKs is signed by the $CHANNEL key" in workflow)

# The emulator drives screens that exist only in a debug build, so it has to pick that variant on
# purpose and say which file it took.
install = open(os.path.join(ROOT, "tools", "emulator-install-check.sh"), encoding="utf-8").read()
# Named, not first-match: the artifact holds a release APK and a debug one, and taking the first
# match once served a release-signed APK to a debug install. The check names the file it needs and
# counts the candidates, so a different artifact is a clear failure rather than a lucky pick.
checkTrue("the install check names the debug variant", "'*x86_64*debug*.apk'" in install)
checkTrue("and refuses to guess if the artifact holds anything else",
	"APK_COUNT" in install and "-ne 1" in install)
checkTrue("and prints which file it installed", 'echo "Installing $APK' in install)

warm = open(os.path.join(ROOT, "tools", "emulator-warm-up.sh"), encoding="utf-8").read()
checkTrue("the warm-up closes the app first", "am force-stop" in warm)
checkTrue("and waits for the Python core", "NVDA core ready" in warm)
# Launching the app does not start Python - the accessibility service does that, and nothing in CI
# enables it - so the warm-up asks for the core through the debug door rather than assuming it.
checkTrue("and asks for the core instead of assuming a launch starts it", "target core" in warm)

print("")
print("%d failed" % fails)
sys.exit(1 if fails else 0)
