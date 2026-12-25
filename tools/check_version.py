#!/usr/bin/env python3
"""Checks the version the app carries, and says which update channel it puts the build on.

    python3 tools/check_version.py --version 0.3.0-beta.2+build.7 --label "0.3.0 build 7 beta"
    python3 tools/check_version.py --version 0.3.0-beta.2+build.7 --tag v0.3.0-beta.2+build.7

The version scheme and the channel rules are in docs/update-channels.md. This is the CI check
that the places which have to agree do agree: build.gradle's versionName, the label in
strings.xml, the tag a release is published under, and - when --walkthrough is given - the page a
new tester reads first, which has to say which build it describes. Prints the channel on success
and exits non-zero, with a line starting "::error::" for GitHub Actions, on anything else.

The walkthrough is part of the gate for the same reason the changelog is: a release that leaves
docs/getting-started.md describing the build before it sends a new tester to instructions that are
not what the app does. Naming the build is the cheap half; the other half is the pass over what is
new, which the failure message asks for and no check can do.
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "main", "python"))
from nvidiator.updateClient import channelOf, parseVersion

VERSION = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")


def humanVersion(version):
	"""0.2.1+build.8 as the app says it: "0.2.1 build 8"."""
	core = re.match(r"^(\d+\.\d+\.\d+)", version).group(1)
	m = re.search(r"\+build\.(\d+)", version)
	return core + (" build " + m.group(1) if m else "")


def checkWalkthrough(path, version, label=None):
	"""The walkthrough has to name the build being released.

	It is compared with the label the app announces when there is one, not with a name derived from
	versionName: a patch on a build is called "0.2.1 build 9 patch 2" while its versionName carries
	the next build number, and the page has to name the build a person is told about."""
	want = label or humanVersion(version)
	try:
		with open(path, encoding="utf-8") as handle:
			text = handle.read()
	except OSError:
		fail("%s cannot be read, so the release cannot check that it describes %s." % (path, want))
	# As flowing text: a version broken across a line is still the version, and the page wraps at
	# 100 columns. The first build the page names is the one it describes - that is the sentence
	# near the top - so a stale headline fails even if the version turns up further down in a
	# changelog mention.
	flat = re.sub(r"\s+", " ", text)
	# The label the app shows carries the channel marker when the build has one - "0.2.2 rc.1
	# build 11" - so the marker is part of the shape this looks for. Without it the gate could
	# never pass for an rc, beta or dev build, because the page cannot name a build the check will
	# not recognise.
	found = re.search(r"\d+\.\d+\.\d+(?: [a-z]+\.\d+)? build \d+(?: patch \d+)?", flat)
	says = found.group(0) if found else "no build at all"
	if says == want:
		return
	fail("%s describes %s, not %s. Update the line near the top that says which build the page "
		"describes - 'Everything here describes **%s**' - and give the walkthrough a pass for "
		"anything new a person will see in %s before releasing it." % (path, says, want, want, want))


def checkPrerelease(version, flag):
	"""The flag may hold a build back, but it may not present one as what it is not.

	The flag has two values and there are four channels, so it cannot name one; the marker can. What
	the flag does is decide who is offered the build: he settled on 25 December 2026 that it is a gate
	rather than a label, so a build on the stable version line may be published as a pre-release, and
	it is then kept off the stable update path until it is promoted. The publish job keeps its
	manifest out of /stable/ for exactly that case, and the app-side rule is the next release's work.
	What is still refused is the other direction: a version whose marker names a channel cannot go out
	as a full release, because the app would follow the marker while the page said otherwise."""
	want = flag.strip().lower() == "true"
	channel = channelOf(version)
	if want and channel == "stable":
		sys.stderr.write("note: %s carries no channel marker, so it is a stable-line build published "
			"as a pre-release. It is kept off the stable update path until it is promoted.\n" % version)
	if not want and channel != "stable":
		fail("%s is on the %s channel by its version, but it would be published as a full release. "
			"A build that is not stable is published as a pre-release; fix the flag rather than the "
			"version." % (version, channel))


def fail(message):
	print("::error::" + message)
	sys.exit(1)


def main():
	ap = argparse.ArgumentParser()
	ap.add_argument("--version", required=True, help="versionName from build.gradle")
	ap.add_argument("--label", help="app_version_label from strings.xml")
	ap.add_argument("--tag", help="release tag, when publishing")
	ap.add_argument("--walkthrough", help="docs/getting-started.md: when given, it has to name this version")
	ap.add_argument("--prerelease", help="the GitHub pre-release flag this release will carry: the "
		"version's channel marker has to agree with it")
	args = ap.parse_args()

	if not VERSION.match(args.version):
		fail("versionName %r is not MAJOR.MINOR.PATCH[-channel.N][+build.N]; see docs/update-channels.md" % args.version)
	if parseVersion(args.version) is None:
		fail("versionName %r cannot be read by the update check" % args.version)

	core = re.match(r"^(\d+\.\d+\.\d+)", args.version).group(1)
	if args.label is not None and not args.label.startswith(core):
		fail("build.gradle says versionName %s but strings.xml app_version_label says %r: the app would announce a version it is not." % (args.version, args.label))

	if args.tag is not None and args.tag != "v" + args.version:
		fail("release tag %r is not v%s: the updater reads the channel from the tag, so a tag that is not the version would put a build on the wrong path." % (args.tag, args.version))

	if args.prerelease is not None:
		checkPrerelease(args.version, args.prerelease)

	if args.walkthrough is not None:
		checkWalkthrough(args.walkthrough, args.version, args.label)

	print(channelOf(args.version))


if __name__ == "__main__":
	main()
