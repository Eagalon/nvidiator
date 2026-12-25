"""A release whose version sorts older than one already on its channel is refused.

Run with Python 3:  python3 tests/test_publish_version.py

The update check only offers a build newer than the one installed, so a release numbered older than
something already on its channel publishes cleanly and reaches nobody. That nearly happened: a
candidate on the 0.2.1 line was numbered 0.2.1-rc.1+build.11, and semver puts a prerelease before
the release it leads to, so it sorted *below* the 0.2.1+build.10 already on the rc channel and
would have been offered to no one. tools/check_publish_version.py is the gate that refuses it, and
what is checked here is that it refuses the right ones for the right reason and lets the rest
through.

What is checked here: a version older than the newest release on its channel is refused and the
message names that release; the same version again is refused; the next version number is let
through; the first release on a channel is let through; a release on another channel does not
count; a candidate on the stable line published as a pre-release is compared with the pre-release
releases it will join rather than with the stable ones; drafts and tags that are not versions are
not compared; and the publish job runs the gate, with the pre-release flag it is really going to
publish with, before it creates the release.
"""
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))

import check_publish_version as gate  # noqa: E402

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


def checkTrue(label, value):
	check(label, bool(value), True)


def releases(*items):
	"""(tag, is a draft, is flagged pre-release) as gh release list reports it."""
	return [{"tagName": t, "isDraft": d, "isPrerelease": p} for (t, d, p) in items]


def run(version, items, prerelease="false", tag=""):
	"""The command as the publish job runs it: (exit code, output)."""
	handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
	json.dump(items, handle)
	handle.close()
	args = [sys.executable, os.path.join(ROOT, "tools", "check_publish_version.py"),
		"--version", version, "--releases", handle.name]
	if tag:
		args += ["--tag", tag]
	if prerelease:
		args += ["--prerelease", prerelease]
	done = subprocess.run(args, capture_output=True, text=True)
	os.unlink(handle.name)
	return done.returncode, done.stdout + done.stderr


# --- the mistake this gate exists for ---------------------------------------------------------

published = releases(("v0.2.1+build.9", False, True), ("v0.2.1+build.10", False, True))
ok, message = gate.judge("0.2.1-rc.1+build.11", published)
check("0.2.1-rc.1+build.11 after 0.2.1+build.10 on rc is refused", ok, False)
checkTrue("and the message names the release it would have sat under", "v0.2.1+build.10" in message)
checkTrue("and says it would have reached nobody", "offered to nobody" in message)

ok, message = gate.judge("0.2.2-rc.1+build.11", published)
check("the next version number is let through", ok, True)
checkTrue("and the message names what it is newer than", "0.2.1+build.10" in message)

# --- the rest of the rule ---------------------------------------------------------------------

ok, message = gate.judge("0.2.1+build.10", published, prerelease=True)
check("the same version again is refused", ok, False)
checkTrue("and the message says it is already published", "already published" in message)

ok, message = gate.judge("0.3.0-dev.1", [])
check("the first release on a channel is let through", ok, True)
checkTrue("and says so", "first one there" in message)

ok, message = gate.judge("0.2.0", releases(("v0.3.0-dev.4", False, False)))
check("a release on another channel does not count", ok, True)

# A build on the stable version line published with the pre-release flag joins the rc releases,
# so that is what it has to be newer than. Comparing it with the stable ones would let it through.
ok, message = gate.judge("0.2.1+build.5", releases(("v0.2.1+build.10", False, True)), prerelease=True)
check("a stable-line candidate published as a pre-release is compared with the pre-release ones", ok, False)
ok, message = gate.judge("0.2.1+build.11", releases(("v0.2.1+build.10", False, False)))
check("and a stable build is compared with the stable releases", ok, True)

ok, message = gate.judge("0.2.2-rc.1", releases(("v0.2.2-rc.1", True, True)))
check("a draft does not count", ok, True)

ok, message = gate.judge("0.2.2-rc.1", releases(("release-2024", False, False), ("v0.2.1+build.10", False, True)))
check("a tag that is not a version does not stop the release", ok, True)
checkTrue("and it is named in the output rather than dropped silently", "release-2024" in message)

ok, message = gate.judge("not-a-version", published)
check("a version that cannot be read is refused", ok, False)

# A release tag is created once. The version comparison is per channel, but the tag is global, so a
# version whose tag is already out cannot be published again however it compares - gh release
# create would fail with a raw error instead of this sentence.
ok, message = gate.judge("0.2.1+build.10", releases(("v0.2.1+build.10", False, True)))
check("a tag that is already published is refused", ok, False)
checkTrue("and the message says the tag is taken", "already published" in message)
checkTrue("and names it", "v0.2.1+build.10" in message)

ok, message = gate.judge("0.2.2-rc.1+build.11", releases(("v0.2.1+build.10", False, True)),
	prerelease=True)
check("a version whose tag is free is not refused for that reason", ok, True)

ok, message = gate.judge("0.2.2-rc.1+build.11", releases(("v0.2.2-rc.1+build.11", True, True)),
	prerelease=True)
check("a draft does not hold the tag", ok, True)

# --- the command the publish job runs ---------------------------------------------------------

code, out = run("0.2.1-rc.1+build.11", published, tag="v0.2.1-rc.1+build.11")
checkTrue("the command exits non-zero when it refuses", code != 0)
checkTrue("with a line GitHub Actions shows as an error", "::error::" in out)
checkTrue("that says what is being refused", "Refusing v0.2.1-rc.1+build.11" in out)

code, out = run("0.2.2-rc.1+build.11", published)
check("the command exits zero when the version is newer", code, 0)

code, out = run("0.2.2-rc.1+build.11", [], prerelease="true")
check("and passes the pre-release flag it is given", code, 0)

# --- the publish job --------------------------------------------------------------------------

workflow = open(os.path.join(ROOT, ".github", "workflows", "android.yml"), encoding="utf-8").read()
publish = workflow.split("name: Publish a pre-release", 1)[1]
checkTrue("the publish job runs the gate", "check_publish_version.py" in publish)
checkTrue("before it creates the release",
	publish.index("check_publish_version.py") < publish.index("gh release create"))
checkTrue("and gives it the pre-release flag it will really publish with",
	'--prerelease "$PRERELEASE"' in publish)
checkTrue("and the release is created with the same flag rather than working it out again",
	'PRERELEASE="${{ steps.channel.outputs.prerelease }}"' in publish)
checkTrue("and the release list it compares against comes from gh",
	"gh release list" in publish and "--json tagName,isDraft,isPrerelease" in publish)

print("")
print("%d failed" % fails)
sys.exit(1 if fails else 0)
