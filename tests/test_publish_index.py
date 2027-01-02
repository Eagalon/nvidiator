"""The update index the app reads before it asks GitHub anything, and the writer it now has.

Run with Python 3:  python3 tests/test_publish_index.py

Why this exists: updateClient.py had a reader for <base>/index.json and a constant naming the file,
and nothing that wrote it. So every update check fell through to GitHub's unauthenticated API, sixty
requests an hour per address, and answered "GitHub refused the update check for now" at busy
moments - the sentence he hit on build 11. tools/publish_patches.py now writes the index on every
publish; this holds the writer to the shape the reader documents, and proves the reader can use what
the writer produces.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "src", "main", "python"))

import publish_patches  # noqa: E402
from nvidiator import updateClient  # noqa: E402

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


def release(tag, prerelease, assets, draft=False, published="2027-01-02T09:00:00Z"):
	return {
		"tag_name": tag, "prerelease": prerelease, "draft": draft, "published_at": published,
		"assets": [{"name": n, "size": s, "digest": "sha256:" + "a" * 64} for n, s in assets],
	}


releases = [
	release("v0.2.2-dev.1+build.7", True, [
		("nvidiator-NVDA-sidebyside-arm64-v8a-release.apk", 90000000),
		("nvidiator-NVDA-sidebyside-universal-release.apk", 95000000),
		("nvidiator-NVDA-sidebyside-arm64-v8a-debug-DEBUG-SIGNED-not-a-release.apk", 1),
		("nvidiator-0.2.2-dev.1-build.6-to-0.2.2-dev.1-build.7-arm64-v8a.patch", 1000),
		("manifest-dev.json", 9000),
		("index.json", 9000),
	]),
	release("v0.2.2-dev.1+build.6", True, [
		("nvidiator-NVDA-sidebyside-arm64-v8a-release.apk", 97000000),
	]),
	release("v0.2.1+build.11", False, [
		("nvidiator-NVDA-sidebyside-arm64-v8a-release.apk", 70000000),
	]),
]

index = publish_patches.buildIndex(releases, "dev", "Eagalon/nvidiator")

check("the schema number the reader expects", index.get("schema"), 1)
check("only builds on this channel", [b["version"] for b in index["builds"]],
	["0.2.2-dev.1+build.7", "0.2.2-dev.1+build.6"])
check("newest first", index["builds"][0]["version"], "0.2.2-dev.1+build.7")
check("pre-release is carried, because About needs it", index["builds"][0]["prerelease"], True)
check("only the two shipped ABIs", sorted(index["builds"][0]["apks"]), ["arm64-v8a", "universal"])
check("no debug-signed APK is offered", [k for k, v in index["builds"][0]["apks"].items() if "-DEBUG-SIGNED" in v["url"]], [])
check("the url is the release's own download path", index["builds"][0]["apks"]["arm64-v8a"]["url"],
	"https://github.com/Eagalon/nvidiator/releases/download/v0.2.2-dev.1+build.7/nvidiator-NVDA-sidebyside-arm64-v8a-release.apk")
check("the size is carried", index["builds"][0]["apks"]["arm64-v8a"]["size"], 90000000)
check("the digest is carried without its prefix", index["builds"][0]["apks"]["arm64-v8a"]["sha256"], "a" * 64)

# The reader the app uses, on what the writer wrote. This is the part that would have caught a reader
# with no writer: the same bytes, through the real parsing and picking code.
builds = index["builds"]
newer = updateClient.pickFromIndex(builds, "0.2.2-dev.1+build.5", "arm64-v8a")
check("a phone on build 5 is offered build 7", (newer or {}).get("version"), "0.2.2-dev.1+build.7")
check("and the url it is given is the release's", (newer or {}).get("url"),
	"https://github.com/Eagalon/nvidiator/releases/download/v0.2.2-dev.1+build.7/nvidiator-NVDA-sidebyside-arm64-v8a-release.apk")
check("a phone on build 5 is told nothing about a build it is not on",
	updateClient.installedEntry(builds, "0.2.2-dev.1+build.5"), None)
newer = updateClient.pickFromIndex(builds, "0.2.2-dev.1+build.7", "arm64-v8a")
check("a phone on build 7 is offered nothing", newer, None)
mine = updateClient.installedEntry(builds, "0.2.2-dev.1+build.7")
check("but the index still knows its own entry", (mine or {}).get("version"), "0.2.2-dev.1+build.7")
check("and knows it was published as a pre-release", (mine or {}).get("prerelease"), True)
check("a universal phone takes the universal APK",
	(updateClient.pickFromIndex(builds, "0.2.2-dev.1+build.5", "universal") or {}).get("version"), "0.2.2-dev.1+build.7")

# A release with no APK is not a build anyone can install.
empty = publish_patches.buildIndex([release("v0.2.2-dev.1+build.8", True, [])], "dev", "Eagalon/nvidiator")
check("a release with no APK is left out", empty["builds"], [])

print("%d failed" % fails)
sys.exit(1 if fails else 0)
