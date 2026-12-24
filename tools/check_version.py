#!/usr/bin/env python3
"""Checks the version the app carries, and says which update channel it puts the build on.

    python3 tools/check_version.py --version 0.3.0-beta.2+build.7 --label "0.3.0 build 7 beta"
    python3 tools/check_version.py --version 0.3.0-beta.2+build.7 --tag v0.3.0-beta.2+build.7

The version scheme and the channel rules are in docs/update-channels.md. This is the CI check
that the three places which have to agree do agree: build.gradle's versionName, the label in
strings.xml, and the tag a release is published under. Prints the channel on success and exits
non-zero, with a line starting "::error::" for GitHub Actions, on anything else.
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "main", "python"))
from nvidiator.updateClient import channelOf, parseVersion

VERSION = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")


def fail(message):
	print("::error::" + message)
	sys.exit(1)


def main():
	ap = argparse.ArgumentParser()
	ap.add_argument("--version", required=True, help="versionName from build.gradle")
	ap.add_argument("--label", help="app_version_label from strings.xml")
	ap.add_argument("--tag", help="release tag, when publishing")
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

	print(channelOf(args.version))


if __name__ == "__main__":
	main()
