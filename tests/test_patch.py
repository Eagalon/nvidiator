"""A patch produces exactly the published APK, and is never used when it cannot be proved.

Run with Python 3:  python3 tests/test_patch.py

An update by patch is only safe if the app can tell, every time, that the file it rebuilt is the file
that was published. This checks the two halves of that against a real pair of zip files built here:
the builder in tools/make_patch.py, and the applier in src/main/python/nvidiator/patchUpdate.py.

What is checked here: a patch round-trips to a byte-identical file; an entry that did not change
costs a copy and not its bytes; a patch built for another base is refused; a patch whose bytes were
damaged is refused and leaves no file behind; a patch that produces the wrong length is refused; the
manifest is only used for the build that is installed and the ABI that is running; a missing manifest
is "no patches" rather than an error; and the app's fallback answers rather than raising, so the full
download always remains possible.
"""
import json
import os
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "src", "main", "python"))

import make_patch  # noqa: E402
import publish_patches  # noqa: E402
from nvidiator import patchUpdate  # noqa: E402

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


def checkTrue(label, value):
	check(label, bool(value), True)


work = tempfile.mkdtemp()


def build_apk(path, entries):
	"""A zip that stands in for an APK: the builder only cares about zip structure and bytes."""
	with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
		for name, data in entries:
			z.writestr(name, data)
	return path


big = b"".join(bytes([i % 251]) * 64 for i in range(2000))          # 128 KB that does not change
small = b"".join(bytes([(i * 7) % 253]) * 32 for i in range(600))    # 19 KB that changes

old = build_apk(os.path.join(work, "old.apk"), [
	("AndroidManifest.xml", b"manifest one"),
	("classes.dex", b"dex v1 " + small),
	("assets/big.bin", big),
])
new = build_apk(os.path.join(work, "new.apk"), [
	("AndroidManifest.xml", b"manifest two, a little longer"),
	("classes.dex", b"dex v2 " + small),
	("assets/big.bin", big),
	("assets/added.bin", b"new file"),
])
other = build_apk(os.path.join(work, "other.apk"), [
	("AndroidManifest.xml", b"something else entirely"),
	("assets/big.bin", big),
])

# --- the builder ------------------------------------------------------------------------------

patch = os.path.join(work, "one.patch")
report = make_patch.make_patch(old, new, patch)
checkTrue("a patch for a small change is published", report["worthIt"])
checkTrue("it is much smaller than the APK", report["bytes"] < report["newBytes"])
checkTrue("the report carries the base it applies to", len(report["baseSha256"]) == 64)
checkTrue("and the sha256 of the APK it produces", len(report["resultSha256"]) == 64)

same = os.path.join(work, "same.patch")
same_report = make_patch.make_patch(new, new, same)
checkTrue("an unchanged APK is a handful of copies", same_report["bytes"] < 400)
check("every region of an identical file is a copy", same_report["adds"], 0)

unrelated = build_apk(os.path.join(work, "unrelated.apk"),
	[("assets/big.bin", os.urandom(120000))])
bad = os.path.join(work, "bad.patch")
bad_report = make_patch.make_patch(old, unrelated, bad)
check("a patch that is not smaller than the APK is not worth publishing", bad_report["worthIt"], False)

# --- the applier ------------------------------------------------------------------------------

out = os.path.join(work, "rebuilt.apk")
result = patchUpdate.applyPatch(old, patch, out)
check("the rebuilt file has the sha256 the patch promised", result["sha256"], report["resultSha256"])
with open(out, "rb") as a, open(new, "rb") as b:
	check("and is byte-identical to the published APK", a.read() == b.read(), True)
check("the length it reports is the real one", result["bytes"], os.path.getsize(new))

wrong = os.path.join(work, "wrong.apk")
try:
	patchUpdate.applyPatch(other, patch, wrong)
	check("a patch built for another base is refused", False, True)
except patchUpdate.PatchError as e:
	checkTrue("a patch built for another base is refused", "different build" in str(e))
check("and nothing is left behind for an installer to find", os.path.exists(wrong), False)

with open(patch, "rb") as f:
	damaged = bytearray(f.read())
damaged[len(damaged) // 2] ^= 0xFF
damaged_path = os.path.join(work, "damaged.patch")
with open(damaged_path, "wb") as f:
	f.write(bytes(damaged))
corrupt = os.path.join(work, "corrupt.apk")
try:
	patchUpdate.applyPatch(old, damaged_path, corrupt)
	check("a damaged patch is refused", False, True)
except patchUpdate.PatchError as e:
	# Either the damage is caught inside a deflate run, or the rebuilt file fails the checksum.
	# Both are refusals; what matters is that neither produces something installable.
	checkTrue("a damaged patch is refused", "damaged" in str(e) or "not the one that was published" in str(e))
check("and its output is removed", os.path.exists(corrupt), False)

with open(patch, "rb") as f:
	head = f.read()
truncated_path = os.path.join(work, "truncated.patch")
with open(truncated_path, "wb") as f:
	f.write(head[:len(head) // 2])
short = os.path.join(work, "short.apk")
try:
	patchUpdate.applyPatch(old, truncated_path, short)
	check("a patch that stops in the middle is refused", False, True)
except patchUpdate.PatchError:
	check("a patch that stops in the middle is refused", True, True)
check("and its output is removed too", os.path.exists(short), False)

not_a_patch = os.path.join(work, "nope.patch")
with open(not_a_patch, "wb") as f:
	f.write(b"this is not a patch at all")
try:
	patchUpdate.applyPatch(old, not_a_patch, os.path.join(work, "nope.apk"))
	check("something that is not a patch is refused", False, True)
except patchUpdate.PatchError as e:
	checkTrue("something that is not a patch is refused", "not a patch" in str(e))

# --- the manifest, and which patch applies -----------------------------------------------------

manifest = {"format": 1, "patches": [{
	"name": "nvidiator-0.2.1-build.9-to-10-arm64.patch",
	"url": "https://example.invalid/p.patch",
	"abi": "arm64-v8a",
	"base": "0.2.1+build.9",
	"result": "0.2.1+build.10",
	"sha256": "a" * 64,
	"resultSha256": "b" * 64,
}]}
check("a patch for this build and this ABI is found",
	patchUpdate.pickPatch(manifest, "0.2.1+build.9", "arm64-v8a", "0.2.1+build.10")["name"],
	"nvidiator-0.2.1-build.9-to-10-arm64.patch")
check("a different installed build finds nothing",
	patchUpdate.pickPatch(manifest, "0.2.1+build.8", "arm64-v8a", "0.2.1+build.10"), None)
check("a different ABI finds nothing",
	patchUpdate.pickPatch(manifest, "0.2.1+build.9", "x86_64", "0.2.1+build.10"), None)
check("a different offered version finds nothing",
	patchUpdate.pickPatch(manifest, "0.2.1+build.9", "arm64-v8a", "0.2.1+build.11"), None)
check("no manifest means no patch", patchUpdate.pickPatch(None, "0.2.1+build.9", "arm64-v8a", "0.2.1+build.10"), None)
check("a patch with no checksums is ignored",
	patchUpdate.pickPatch({"format": 1, "patches": [{"base": "0.2.1+build.9", "result": "0.2.1+build.10",
		"abi": "arm64-v8a", "url": "https://example.invalid/p.patch"}]},
		"0.2.1+build.9", "arm64-v8a", "0.2.1+build.10"), None)

# --- the app's fallback answers rather than raising ---------------------------------------------

real_fetch = patchUpdate.fetchManifest
real_download = patchUpdate.downloadPatch
try:
	patchUpdate.fetchManifest = lambda url=None: None
	answer = json.loads(patchUpdate.patchJson("0.2.1+build.9", "arm64-v8a", old, work, "0.2.1+build.10", "rc"))
	check("no manifest at all falls back to the full download", "fallback" in answer, True)

	patchUpdate.fetchManifest = lambda url=None: {"format": 1, "patches": []}
	answer = json.loads(patchUpdate.patchJson("0.2.1+build.9", "arm64-v8a", old, work, "0.2.1+build.10", "rc"))
	check("no patch for this build falls back", answer.get("fallback"), "no patch for this build")

	patchUpdate.fetchManifest = lambda url=None: manifest
	patchUpdate.downloadPatch = lambda url, dest, name: patch
	answer = json.loads(patchUpdate.patchJson("0.2.1+build.9", "arm64-v8a", old, work, "0.2.1+build.10", "rc"))
	check("a patch whose checksum does not match its manifest entry falls back",
		answer.get("fallback"), "the patch did not match its checksum")

	# The applier removes the downloaded patch once it has used it, so this step gets its own copy.
	second = os.path.join(work, "second.patch")
	make_patch.make_patch(old, new, second)
	patchUpdate.downloadPatch = lambda url, dest, name: second
	entry = dict(manifest["patches"][0])
	entry["sha256"] = patchUpdate._sha256File(second)
	entry["resultSha256"] = make_patch._sha256(new).hex()
	patchUpdate.fetchManifest = lambda url=None: {"format": 1, "patches": [entry]}
	answer = json.loads(patchUpdate.patchJson("0.2.1+build.9", "arm64-v8a", old, work, "0.2.1+build.10", "rc"))
	check("a patch that rebuilds the right file is used", answer.get("sha256"), report["resultSha256"])
	checkTrue("and its path is handed to the installer", answer.get("patched", "").endswith(".apk"))

	third = os.path.join(work, "third.patch")
	make_patch.make_patch(old, new, third)
	patchUpdate.downloadPatch = lambda url, dest, name: third
	entry2 = dict(entry)
	entry2["sha256"] = patchUpdate._sha256File(third)
	entry2["resultSha256"] = "c" * 64
	patchUpdate.fetchManifest = lambda url=None: {"format": 1, "patches": [entry2]}
	answer = json.loads(patchUpdate.patchJson("0.2.1+build.9", "arm64-v8a", old, work, "0.2.1+build.10", "rc"))
	check("a rebuild that does not match the published APK falls back",
		answer.get("fallback"), "the rebuilt APK is not the published one")
finally:
	patchUpdate.fetchManifest = real_fetch
	patchUpdate.downloadPatch = real_download

# --- the release side ---------------------------------------------------------------------------

check("an arm64 asset is recognised", publish_patches._abiOf("nvidiator-NVDA-sidebyside-arm64-v8a-debug.apk"), "arm64-v8a")
check("an x86_64 asset is recognised", publish_patches._abiOf("nvidiator-NVDA-sidebyside-x86_64-debug.apk"), "x86_64")
check("the universal asset is recognised", publish_patches._abiOf("nvidiator-NVDA-sidebyside-universal-debug.apk"), "universal")
check("a non-APK asset is not", publish_patches._abiOf("notes.txt"), None)
check("a patch name is safe for the host",
	publish_patches._slug("0.2.1+build.9"), "0.2.1-build.9")

releases = [
	{"tag_name": "v0.2.1+build.10", "draft": False, "assets": [{"name": "a-arm64-v8a.apk"}]},
	{"tag_name": "v0.2.1+build.9", "draft": False, "assets": [{"name": "b-arm64-v8a.apk"}]},
	{"tag_name": "v0.2.1+build.8", "draft": False, "assets": [{"name": "c-arm64-v8a.apk"}]},
	{"tag_name": "v0.2.1+build.7", "draft": True, "assets": [{"name": "d-arm64-v8a.apk"}]},
]
pairs = publish_patches._releasePairs(releases)
check("the newest pair is the newest release and the one before it", pairs[0][0]["tag_name"], "v0.2.1+build.10")
check("and its base is the previous release", pairs[0][1]["tag_name"], "v0.2.1+build.9")
check("a draft release is never a base", all(p[1]["tag_name"] != "v0.2.1+build.7" for p in pairs), True)

print("%d failed" % fails)
sys.exit(1 if fails else 0)
