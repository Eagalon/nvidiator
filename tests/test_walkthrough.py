"""The release gate refuses a walkthrough that describes an older build.

Run with Python 3:  python3 tests/test_walkthrough.py

The changelog gate already refuses a release with no changelog entry. This is the same rule for
the page a new tester reads first: docs/getting-started.md has to name the build being released.
It was found describing build 7 while build 8 was out, which is exactly what nothing was checking.

What is checked here: that the real tree passes, that a walkthrough naming an older build fails
with a message that says what to do, that a walkthrough naming no build at all fails, that a
version split across a line break still counts, and that both the CI job and the publish job run
the check with the walkthrough - a gate only one of them runs is a gate with a hole in it.
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
TOOL = os.path.join(ROOT, "tools", "check_version.py")
DOC = os.path.join(ROOT, "docs", "getting-started.md")
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "android.yml")
GRADLE = os.path.join(ROOT, "build.gradle")
STRINGS = os.path.join(ROOT, "src", "main", "res", "values", "strings.xml")

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


def run(version, walkthrough):
	proc = subprocess.run([sys.executable, TOOL, "--version", version, "--label", label_of(),
		"--walkthrough", walkthrough], capture_output=True, text=True)
	return proc.returncode, (proc.stdout + proc.stderr).strip()


def label_of():
	with open(STRINGS, encoding="utf-8") as handle:
		m = re.search(r'<string name="app_version_label">([^<]+)</string>', handle.read())
	return m.group(1)


def version_of():
	with open(GRADLE, encoding="utf-8") as handle:
		return re.search(r'versionName\s*=\s*"([^"]+)"', handle.read()).group(1)


def temp_doc(text):
	handle = tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8")
	handle.write(text)
	handle.close()
	return handle.name


version = version_of()
label = label_of()
# The page has to name the build the app announces, which is the label: a patch on a build keeps
# its own name ("0.2.1 build 9 patch 2") while versionName carries the next build number.
human = label

with open(DOC, encoding="utf-8") as handle:
	doc = handle.read()

# --- the tree as it stands ---------------------------------------------------------------------

code, out = run(version, DOC)
check("the walkthrough in the tree names this build, so the gate passes", code, 0)
# The channel this tree is on comes from its own version, so a branch building a dev or rc probe
# must not fail a test that hardcoded "stable": the check has to print the marker the tree carries.
channel = version.split("+")[0].split("-")[1].split(".")[0] if "-" in version.split("+")[0] else "stable"
check("and the check prints the channel the version carries", out, channel)
# A label on a marked version line carries the marker, so the shape the gate looks for has to allow
# one: otherwise an rc, beta or dev build could never pass this check, and the version being
# prepared for release is an rc.
def run_labelled(version, label, text):
	path = temp_doc(text)
	try:
		proc = subprocess.run([sys.executable, TOOL, "--version", version, "--label", label,
			"--walkthrough", path], capture_output=True, text=True)
		return proc.returncode, (proc.stdout + proc.stderr).strip()
	finally:
		os.unlink(path)


marked = "This page describes the build. Everything here describes **0.2.2 rc.1 build 11**, the " \
	"pre-release on the Releases page.\n"
code, out = run_labelled("0.2.2-rc.1+build.11", "0.2.2 rc.1 build 11", marked)
check("a marked label is recognised", code, 0)
check("and the check prints its channel", out, "rc")
code, out = run_labelled("0.2.2-dev.1+build.12", "0.2.2 dev.1 build 12",
	"This page describes the build. Everything here describes **0.2.2 dev.1 build 12**.\n")
check("a dev marker is recognised too", code, 0)
code, out = run_labelled("0.2.2-rc.1+build.11", "0.2.2 rc.1 build 11",
	"This page describes the build. Everything here describes **0.2.1 build 9 patch 2**.\n")
check("a page naming the older build still fails", code, 1)

check("the page names this build near the top", re.search(r"\*\*%s\*\*" % re.escape(human), doc) is not None, True)

# --- an older build, which is what was found ---------------------------------------------------

stale = temp_doc(doc.replace("**%s**" % human, "**0.2.1 build 7**"))
code, out = run(version, stale)
check("a walkthrough naming an older build fails the gate", code, 1)
check("the failure says which build the page describes", "describes 0.2.1 build 7" in out, True)
check("and which one it should", ("not %s" % human) in out, True)
check("it names the file it read", stale in out, True)
check("it says which line to change", "Everything here describes" in out, True)
check("it asks for a pass over what is new", "give the walkthrough a pass for anything new a person will see" in out, True)
check("and it is an error line for CI", out.startswith("::error::"), True)

# --- a page that names no build at all ---------------------------------------------------------

# \s+ rather than a space: the headline may be wrapped, and a wrapped version is still a version.
# The marker is part of the shape here too: a dev, beta or rc build is called "0.2.2 dev.1 build 1",
# so a pattern that only knew "0.2.2 build 1" left the label in the page and the gate rightly passed.
plain = temp_doc(re.sub(r"\d+\.\d+\.\d+(?:\s+[a-z]+\.\d+)?\s+build\s+\d+(?:\s+patch\s+\d+)?",
	"the current build", doc))
code, out = run(version, plain)
check("a walkthrough that names no build fails", code, 1)
check("and says so plainly", "no build at all" in out, True)

# --- a version broken across a line is still the version ----------------------------------------

# The wrap keeps the word "build": the page breaks the line, not the version.
wrapped_head = ("**%s\nbuild %s**" % tuple(human.split(" build ", 1))) if " build " in human else "**%s**" % human
wrapped = temp_doc(doc.replace("**%s**" % human, wrapped_head))
code, out = run(version, wrapped)
check("a version wrapped onto the next line still counts", code, 0)

# --- the label is what the gate compares against -----------------------------------------------

# The wrong label has to be on the same version line as the tree, because a label that names another
# version at all is refused earlier, for a different reason. Hardcoding "0.2.1 build 9" here made
# this test fail the day the tree moved to 0.2.2, which is a test measuring its own assumption.
wrong_label = re.match(r"^(\d+\.\d+\.\d+)", version).group(1) + " build 9"
proc = subprocess.run([sys.executable, TOOL, "--version", version, "--label", wrong_label,
	"--walkthrough", DOC], capture_output=True, text=True)
check("a label that does not match the page fails the gate", proc.returncode, 1)
check("and the failure names the label the app announces", ("not %s." % wrong_label) in proc.stdout + proc.stderr, True)

# --- the flag and the version have to agree on the channel --------------------------------------

def run_flag(version, flag):
	proc = subprocess.run([sys.executable, TOOL, "--version", version, "--prerelease", flag],
		capture_output=True, text=True)
	return proc.returncode, (proc.stdout + proc.stderr).strip()

# The flag decides who is offered the build, so a build on the stable line may be published as a
# pre-release and is then held back from stable installs until it is promoted. He settled that on
# 25 December 2026: "the flag IS a gate". What stays refused is the other direction, a build whose
# version names a channel going out as a full release.
code, out = run_flag("0.2.1+build.10", "true")
check("a stable-line build may be published as a pre-release", code, 0)
check("and the gate says it is kept off the stable update path", "kept off the stable update path" in out, True)
code, out = run_flag("0.2.1-rc.3", "true")
check("an rc version published as a pre-release passes", code, 0)
code, out = run_flag("0.2.1-rc.3", "false")
check("an rc version published as a full release is refused", code, 1)
code, out = run_flag("0.3.0", "false")
check("a stable version published as a full release passes", code, 0)

# --- the gate runs where a release happens -----------------------------------------------------

with open(WORKFLOW, encoding="utf-8") as handle:
	workflow = handle.read()
check("CI runs the check with the walkthrough",
	"check_version.py --version \"$VERSION\" --label \"$LABEL\" \\\n                    --walkthrough docs/getting-started.md" in workflow, True)
check("and the publish job does too, with the label the app announces",
	"check_version.py --version \"$VERSION\" --tag \"$TAG\" \\\n                    --label \"$LABEL\" --walkthrough docs/getting-started.md" in workflow, True)
check("both call sites, not just one", workflow.count("--walkthrough docs/getting-started.md"), 2)

print("%d failed" % fails)
sys.exit(1 if fails else 0)
