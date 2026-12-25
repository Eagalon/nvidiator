#!/usr/bin/env python3
"""Refuses a release whose version sorts older than the newest one already on its channel.

	gh release list --repo OWNER/REPO --limit 200 --json tagName,isDraft,isPrerelease \
		> "$RUNNER_TEMP/releases.json"
	python3 tools/check_publish_version.py --version 0.2.2-rc.1+build.11 \
		--tag v0.2.2-rc.1+build.11 --releases "$RUNNER_TEMP/releases.json"

The update check only ever offers a build that is newer than the one installed
(`updateClient.isNewer`), so a release whose version sorts older than one already on its channel
publishes cleanly, reads fine on the release page, and reaches nobody. That is not hypothetical:
`0.2.1-rc.1+build.11` sorts before the `0.2.1+build.10` already on the rc channel, because semver
puts a prerelease before the release it leads to, so every install would have been offered
nothing. The fix was the next version number; this is the check that keeps the mistake from
happening silently a second time.

The comparison uses the app's own comparator, and the channel of an existing release is worked out
the way the app works it out (`updateClient.releaseChannel`): the marker in its tag, and the
GitHub pre-release flag when the tag carries none. The channel of the build being published comes
from its version and the flag it will be published with, so a candidate on the stable line that is
published as a pre-release is compared with the pre-release releases it will actually join.

Prints what it compared. Exits non-zero, with a line starting "::error::" for GitHub Actions, when
the release must not go out. Drafts are ignored. A tag that is not a version is skipped with a
notice rather than failing the release: the repository has older tags, and one of them is not a
reason to stop publishing.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "main", "python"))
from nvidiator.updateClient import compareVersions, parseVersion, releaseChannel  # noqa: E402


def fail(message):
	print("::error::" + message)
	sys.exit(1)


def newestOnChannel(version, releases, prerelease=False):
	"""(the newest release on this version's channel, tags that could not be read as versions)."""
	channel = releaseChannel(version, prerelease)
	newest = None
	skipped = []
	for release in releases if isinstance(releases, list) else []:
		if not isinstance(release, dict) or release.get("isDraft"):
			continue
		tag = str(release.get("tagName") or "")
		if not tag:
			continue
		if parseVersion(tag) is None:
			skipped.append(tag)
			continue
		if releaseChannel(tag, bool(release.get("isPrerelease"))) != channel:
			continue
		if newest is None or compareVersions(tag, newest) > 0:
			newest = tag
	return newest, skipped


def tagTaken(tag, releases):
	"""The published release already using this tag, or None.

	A release tag is created once and never reused, so a version whose tag is already out cannot be
	published again however it compares with anything - gh release create would just fail. This is
	checked across every channel on purpose: the tag is global, even though the version comparison
	is per channel."""
	want = (tag or "").strip().lstrip("vV").lower()
	for release in releases if isinstance(releases, list) else []:
		if not isinstance(release, dict) or release.get("isDraft"):
			continue
		name = str(release.get("tagName") or "")
		if name.lstrip("vV").lower() == want:
			return name
	return None


def judge(version, releases, prerelease=False, tag=""):
	"""(may this release go out, and what to say about it)."""
	version = (version or "").strip()
	if parseVersion(version) is None:
		return False, ("'%s' is not a version this project can order, so it cannot be compared with "
			"what is already published." % version)
	tag = tag or ("v" + version)
	taken = tagTaken(tag, releases)
	if taken:
		return False, ("the tag %s is already published, as %s. A release tag is created once and "
			"never reused, so this needs a new version rather than a second release of this one." % (
				tag, taken))
	channel = releaseChannel(version, prerelease)
	newest, skipped = newestOnChannel(version, releases, prerelease)
	note = ""
	if skipped:
		note = " Not compared, because they are not versions: %s." % ", ".join(sorted(skipped))
	if newest is None:
		return True, "no release on the %s channel yet, so %s is the first one there.%s" % (
			channel, version, note)
	order = compareVersions(version, newest)
	if order > 0:
		return True, "%s is newer than %s, the newest release on the %s channel.%s" % (
			version, newest.lstrip("vV"), channel, note)
	if order == 0:
		return False, ("%s is already published on the %s channel as %s. A release has to be a later "
			"version than the one it replaces, so bump the version and publish that.%s" % (
				version, channel, newest, note))
	return False, ("%s sorts older than %s, which is already published on the %s channel. The update "
		"check only offers a build newer than the one installed, so this release would publish and be "
		"offered to nobody. Publish a version that sorts after %s: a candidate for the next release "
		"carries the next version number, because semver puts a prerelease before the release it "
		"leads to, so 0.2.1-rc.1 is older than 0.2.1.%s" % (version, newest, channel, newest, note))


def main():
	ap = argparse.ArgumentParser(
		description="Refuse a release whose version sorts older than the newest release on its channel.")
	ap.add_argument("--version", required=True, help="the versionName of the build being published")
	ap.add_argument("--tag", default="", help="the tag it will be published under, for the message")
	ap.add_argument("--prerelease", default="false",
		help="the pre-release flag it will be published with: true, false, or empty to follow the version")
	ap.add_argument("--releases", required=True,
		help="JSON from: gh release list --json tagName,isDraft,isPrerelease")
	args = ap.parse_args()

	try:
		with open(args.releases, encoding="utf-8") as handle:
			releases = json.load(handle)
	except (OSError, ValueError) as e:
		fail("%s could not be read as the release list (%s), so this release cannot check what it "
			"replaces." % (args.releases, e))

	tag = args.tag or ("v" + args.version.strip())
	flag = str(args.prerelease).strip().lower()
	prerelease = True if flag == "true" else False
	ok, message = judge(args.version, releases, prerelease, tag)
	if not ok:
		fail("Refusing %s: %s" % (tag, message))
	print("%s: %s" % (tag, message))


if __name__ == "__main__":
	main()
