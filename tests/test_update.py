"""Desktop tests for the app's update check and channel rules (run with Python 3.11+).

python3 tests/test_update.py

Checks the version grammar the release tags have to match, which channel an installed version
follows, that a build on one channel is never offered a build from a more adventurous one, how
two versions are ordered (including two rebuilds of the same version), which APK is picked for
this phone, and what the app does with a list of releases from GitHub.
"""
import http.server
import json
import os
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src", "main", "python"))
from nvidiator import updateClient as u

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


# --- the version grammar -----------------------------------------------------------------------

check("a plain version", u.parseVersion("0.2.1")["core"], (0, 2, 1))
check("a plain version has no channel marker", u.parseVersion("0.2.1")["pre"], [])
check("build metadata is read", u.parseVersion("0.2.1+build.4")["build"], 4)
check("a tag's leading v is ignored", u.parseVersion("v0.3.0")["text"], "0.3.0")
check("a beta marker", u.parseVersion("0.3.0-beta.2")["pre"], ["beta", "2"])
check("marker and build together", u.parseVersion("0.3.0-dev.1+build.9")["build"], 9)
check("a word is not a version", u.parseVersion("latest"), None)
check("a two-part version is not a version", u.parseVersion("0.3"), None)

# --- which channel a version follows -----------------------------------------------------------

for text, want in [
	("0.2.1", "stable"), ("0.2.1+build.4", "stable"), ("0.3.0-beta.2", "beta"),
	("0.3.0-dev.5", "dev"), ("0.3.0-rc.1", "rc"), ("0.3.0-alpha.1", "rc"),
	("0.3.0-something.1", "rc"),
]:
	check("channel of " + text, u.channelOf(text), want)

check("a stable install accepts stable builds and nothing else",
	[c for c in u.CHANNELS if u.accepts("stable", c)], ["stable"])
check("an rc install accepts rc and stable",
	[c for c in u.CHANNELS if u.accepts("rc", c)], ["stable", "rc"])
check("a beta install accepts beta, rc and stable",
	[c for c in u.CHANNELS if u.accepts("beta", c)], ["stable", "rc", "beta"])
check("a dev install accepts everything", [c for c in u.CHANNELS if u.accepts("dev", c)], list(u.CHANNELS))
check("no install accepts a channel above its own",
	[c for c in u.CHANNELS if u.accepts("rc", c)], ["stable", "rc"])

# --- ordering ----------------------------------------------------------------------------------

def order(a, b):
	return u.compareVersions(a, b)


check("a later patch is newer", order("0.2.2", "0.2.1"), 1)
check("a later minor is newer", order("0.3.0", "0.2.9"), 1)
check("a beta of a later version beats an older stable", order("0.3.0-beta.1", "0.2.9"), 1)
check("a release beats its own beta", order("0.3.0", "0.3.0-beta.9"), 1)
check("beta 2 beats beta 1", order("0.3.0-beta.2", "0.3.0-beta.1"), 1)
check("beta 10 beats beta 9", order("0.3.0-beta.10", "0.3.0-beta.9"), 1)
check("a rebuild is newer than the build before it", order("0.2.1+build.5", "0.2.1+build.4"), 1)
check("the same build is not newer", order("0.2.1+build.4", "0.2.1+build.4"), 0)
check("a beta of 0.2.1 is older than 0.2.1", order("0.2.1-beta.1", "0.2.1"), -1)
check("isNewer is false for the same build", u.isNewer("0.2.1+build.4", "0.2.1+build.4"), False)
check("isNewer is false for something unreadable", u.isNewer("nightly", "0.2.1"), False)

# --- which release an install is offered -------------------------------------------------------

def release(tag, apk="nvidiator-sidebyside-arm64-v8a-debug-DEBUG-SIGNED-not-a-release.apk", draft=False, size=1000,
		prerelease=False):
	return {
		"tag_name": tag, "draft": draft, "prerelease": prerelease, "name": tag,
		"body": "notes for " + tag,
		"published_at": "2026-12-24T00:00:00Z",
		"assets": [{"name": apk, "browser_download_url": "https://example.test/" + apk, "size": size}],
	}

RELEASES = [
	release("v0.2.1+build.4"),
	release("v0.3.0-beta.1"),
	release("v0.3.0-beta.2"),
	release("v0.3.0-dev.1"),
	release("v0.4.0-dev.3"),
	release("v0.5.0", draft=True),
]

# The channel is the version marker and nothing else: a stable install takes stable builds and
# refuses everything above it, however the release is flagged. The flag decides how a release is
# announced, not who receives it - if it gated receipt, a pre-release build would reach only the
# people following pre-releases, and since every release here is published as a pre-release unless
# stated otherwise, nothing would ever reach a stable install.
check("a stable install is not offered a dev build, though it is newer",
	u.pickRelease(RELEASES, "0.2.1+build.4"), None)
check("a stable install refuses a dev build even when it is not flagged pre-release",
	u.pickRelease([release("v0.9.0-dev.1", prerelease=False)], "0.2.1"), None)
check("a stable install refuses a beta",
	u.pickRelease([release("v0.9.0-beta.1")], "0.2.1"), None)
check("a stable install is offered a newer stable build",
	u.pickRelease([release("v0.2.1+build.9")], "0.2.1+build.4")["version"], "0.2.1+build.9")
check("a stable install is offered a stable-line build published as a pre-release",
	u.pickRelease([release("v0.2.1+build.8", prerelease=True)], "0.2.1+build.7")["version"], "0.2.1+build.8")
check("and a stable install still gets nothing when nothing is newer",
	u.pickRelease([release("v0.2.1+build.6", prerelease=True)], "0.2.1+build.7"), None)
check("a stable install takes the newest stable build, not the newer dev one",
	u.pickRelease(RELEASES + [release("v0.3.0")], "0.2.1+build.4")["version"], "0.3.0")
check("a beta install is offered the newest beta, not the dev build",
	u.pickRelease(RELEASES, "0.2.1-beta.1")["version"], "0.3.0-beta.2")
check("a beta install takes a newer stable over an older beta",
	u.pickRelease(RELEASES + [release("v0.3.0")], "0.2.1-beta.1")["version"], "0.3.0")
check("a dev install is offered the newest dev build",
	u.pickRelease(RELEASES, "0.2.1-dev.1")["version"], "0.4.0-dev.3")
check("a pre-release install is offered the newest pre-release", u.pickRelease(
	[release("v0.3.0-rc.1"), release("v0.3.0-rc.2")], "0.2.1-rc.1")["version"], "0.3.0-rc.2")
check("a draft is never offered", u.pickRelease([release("v0.9.0", draft=True)], "0.2.1"), None)
check("a release with no APK is skipped",
	u.pickRelease([{"tag_name": "v0.9.0", "assets": []}], "0.2.1"), None)
check("an unreadable tag is skipped", u.pickRelease([{"tag_name": "latest", "assets": [
	{"name": "x.apk", "browser_download_url": "https://e.test/x.apk", "size": 1}]}], "0.2.1"), None)
check("the newest of two candidates wins", u.pickRelease(
	[release("v0.3.0"), release("v0.3.1")], "0.2.1")["version"], "0.3.1")
# A build can be published as a pre-release while sitting on the stable version line. Under this
# branch's rule a stable install is offered it too: an install with no channel marker follows every
# channel, so a candidate build reaches the people already running one.
check("a pre-release-flagged build on the stable line is offered to a stable install",
	u.pickRelease([release("v0.2.1+build.6", prerelease=True)], "0.2.1+build.5")["version"], "0.2.1+build.6")
check("the same build is offered to an install that follows pre-releases",
	u.pickRelease([release("v0.2.1+build.6", prerelease=True)], "0.2.1-rc.1")["version"], "0.2.1+build.6")
check("without the flag a stable install is offered it",
	u.pickRelease([release("v0.2.1+build.6")], "0.2.1+build.5")["version"], "0.2.1+build.6")
check("a tag that names a channel keeps that channel over the flag",
	u.pickRelease([release("v0.2.2-dev.1", prerelease=False)], "0.2.1-dev.1")["channel"], "dev")

check("the same version is never offered as an update",
	u.pickRelease([release("v0.2.1+build.4")], "0.2.1+build.4"), None)
check("a rebuild of the same version is offered",
	u.pickRelease([release("v0.2.1+build.5")], "0.2.1+build.4")["version"], "0.2.1+build.5")

# The asset for this phone: its own ABI, else universal, and a debug-signed build is marked
# because it cannot be installed over a signed one.
both = {"tag_name": "v0.3.0", "assets": [
	{"name": "nvidiator-sidebyside-x86_64-debug-DEBUG-SIGNED-not-a-release.apk", "browser_download_url": "https://e.test/x86.apk", "size": 5},
	{"name": "nvidiator-sidebyside-arm64-v8a-debug-DEBUG-SIGNED-not-a-release.apk", "browser_download_url": "https://e.test/arm.apk", "size": 6},
	{"name": "nvidiator-sidebyside-universal-debug-DEBUG-SIGNED-not-a-release.apk", "browser_download_url": "https://e.test/u.apk", "size": 7},
]}
check("the phone's own ABI is chosen", u.pickRelease([both], "0.2.1", "arm64-v8a")["url"], "https://e.test/arm.apk")
check("the other ABI gets its own", u.pickRelease([both], "0.2.1", "x86_64")["url"], "https://e.test/x86.apk")
check("an unknown ABI falls back to universal",
	u.pickRelease([both], "0.2.1", "armeabi-v7a")["url"], "https://e.test/u.apk")
check("a debug-signed asset is marked", u.pickRelease([both], "0.2.1", "arm64-v8a")["debugSigned"], True)
check("notes come along", u.pickRelease([release("v0.3.0")], "0.2.1")["notes"], "notes for v0.3.0")


# --- the real fetch, against a local server ----------------------------------------------------

class Github(http.server.BaseHTTPRequestHandler):
	state = {"payload": RELEASES, "code": 200, "bytes": b"", "type": "application/json"}

	def do_GET(self):
		body = json.dumps(Github.state["payload"]).encode("utf-8") if Github.state["type"] == "application/json" else Github.state["bytes"]
		self.send_response(Github.state["code"])
		self.send_header("Content-Type", Github.state["type"])
		self.send_header("Content-Length", str(len(body)))
		self.end_headers()
		self.wfile.write(body)

	def log_message(self, *a):
		pass


server = http.server.HTTPServer(("127.0.0.1", 0), Github)
threading.Thread(target=server.serve_forever, daemon=True).start()
API = "http://127.0.0.1:%d/releases" % server.server_port
u._allowInsecure = True
# The host's index is asked before GitHub now. Point it at this server's 404 path so these tests
# are about GitHub alone and never reach the real host; the index has its own section below.
u.UPDATES_BASE = "http://127.0.0.1:%d/no-index-here" % server.server_port

check("the check finds the beta for a beta install",
	u.check("0.2.1-beta.1", "arm64-v8a", API)["version"], "0.3.0-beta.2")
# Every release in that list above 0.2.1+build.4 is a beta or a dev build, and a stable install
# takes none of them: the newest one it is offered is nothing at all.
check("a stable install is offered none of the newer beta and dev builds",
	u.check("0.2.1+build.4", "arm64-v8a", API), None)

Github.state["code"], Github.state["payload"] = 404, {}
try:
	u.check("0.2.1", "", API)
	check("a 404 raises", False, True)
except u.UpdateError as e:
	check("a 404 is explained", "No releases" in str(e), True)

Github.state["code"], Github.state["payload"] = 200, {"not": "a list"}
check("a list that is not a list finds nothing", u.check("0.2.1", "", API), None)

Github.state["code"], Github.state["payload"] = 200, RELEASES
check("checkJson never raises, and offers a stable install nothing when the newer builds are all "
	"above it",
	json.loads(u.checkJson("0.2.1+build.4", "arm64-v8a", API))["available"], False)
check("checkJson names the channel of the release it offers",
	json.loads(u.checkJson("0.2.1-dev.1", "arm64-v8a", API))["channel"], "dev")
Github.state["code"] = 500
check("checkJson turns a server error into a message",
	"error" in json.loads(u.checkJson("0.2.1", "", API)), True)

# --- the release index on the host -------------------------------------------------------------

def build(version, channel=None, prerelease=True, abis=("arm64-v8a", "universal")):
	return {
		"version": version,
		"channel": channel or u.channelOf(version),
		"prerelease": prerelease,
		"published": "2026-12-25T20:00:00Z",
		"apks": dict((a, {"url": "https://e.test/%s-%s.apk" % (version, a), "size": 1000}) for a in abis),
	}

INDEX = [build("0.3.0-dev.2"), build("0.3.0-beta.1"), build("0.2.2"), build("0.2.1+build.9")]

check("the index offers a dev install its newest acceptable build",
	u.pickFromIndex(INDEX, "0.2.1-dev.1", "arm64-v8a")["version"], "0.3.0-dev.2")
check("a stable install is offered only the stable build",
	u.pickFromIndex(INDEX, "0.2.1+build.4", "arm64-v8a")["version"], "0.2.2")
check("a build the install already has is not offered",
	u.pickFromIndex(INDEX, "0.2.2", "arm64-v8a"), None)
check("a build with no APK for this phone is skipped",
	u.pickFromIndex([build("0.3.0", abis=("x86_64",))], "0.2.1", "arm64-v8a"), None)
check("the pre-release flag comes through with the build",
	u.pickFromIndex(INDEX, "0.2.1", "arm64-v8a")["prerelease"], True)
check("the APK for this phone is chosen from the map",
	u.pickFromIndex(INDEX, "0.2.1", "arm64-v8a")["url"], "https://e.test/0.2.2-arm64-v8a.apk")
check("and the universal one when this phone's is not there",
	u.pickFromIndex([build("0.3.0", abis=("universal",))], "0.2.1", "arm64-v8a")["url"],
	"https://e.test/0.3.0-universal.apk")
check("what the index says about the installed build",
	u.installedEntry(INDEX, "0.2.2")["prerelease"], True)
check("and nothing when it does not list it", u.installedEntry(INDEX, "0.1.0"), None)


class Host(http.server.BaseHTTPRequestHandler):
	state = {"code": 200, "payload": {"schema": 1, "builds": INDEX}}

	def do_GET(self):
		body = json.dumps(Host.state["payload"]).encode("utf-8")
		self.send_response(Host.state["code"])
		self.send_header("Content-Type", "application/json")
		self.send_header("Content-Length", str(len(body)))
		self.end_headers()
		self.wfile.write(body)

	def log_message(self, *a):
		pass


host = http.server.HTTPServer(("127.0.0.1", 0), Host)
threading.Thread(target=host.serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:%d/updates" % host.server_port

Github.state["code"], Github.state["payload"] = 200, RELEASES
answer = json.loads(u.checkJson("0.2.1+build.4", "arm64-v8a", API, BASE))
check("the host's index is asked first", answer["source"], "host")
check("and its answer is what the app uses", answer["version"], "0.2.2")
check("the answer carries what the index says about the installed build",
	json.loads(u.checkJson("0.2.2", "arm64-v8a", API, BASE))["installed"]["channel"], "stable")

Host.state["code"] = 404
answer = json.loads(u.checkJson("0.2.1-dev.1", "arm64-v8a", API, BASE))
check("a host with no index falls back to GitHub", answer["source"], "github")
check("and GitHub's answer is used", answer["version"], "0.4.0-dev.3")

Host.state["code"] = 200
Github.state["code"] = 500
answer = json.loads(u.checkJson("0.2.1+build.4", "arm64-v8a", API, BASE))
check("a host that answers wins even when GitHub is broken", answer["source"], "host")

Host.state["code"] = 500
answer = json.loads(u.checkJson("0.2.1+build.4", "arm64-v8a", API, BASE))
check("neither answering is an error, not an up-to-date answer", "error" in answer, True)
check("and the error says the host was tried", "hostError" in answer, True)

Host.state["code"] = 200
Host.state["payload"] = {"schema": 1}
Github.state["code"], Github.state["payload"] = 200, RELEASES
check("an index with no builds in it is not an answer",
	json.loads(u.checkJson("0.2.1", "", API, BASE))["source"], "github")


# --- downloading -------------------------------------------------------------------------------

Github.state["code"], Github.state["payload"], Github.state["type"] = 200, None, "application/vnd.android.package-archive"
Github.state["bytes"] = b"PK\x03\x04" + b"x" * 500
import tempfile
dest = tempfile.mkdtemp()
path = u.download(API, dest, "update.apk")
check("the download lands on disk", os.path.getsize(path), 504)
check("under the name it was given", os.path.basename(path), "update.apk")

old = u.MAX_APK_BYTES
u.MAX_APK_BYTES = 100
try:
	u.download(API, dest, "too-big.apk")
	check("an oversized download raises", False, True)
except u.UpdateError as e:
	check("an oversized download is refused", "too big" in str(e), True)
check("and leaves no file behind", os.path.exists(os.path.join(dest, "too-big.apk")), False)
u.MAX_APK_BYTES = old

Github.state["bytes"] = b""
try:
	u.download(API, dest, "empty.apk")
	check("an empty download raises", False, True)
except u.UpdateError as e:
	check("an empty download is refused", "empty" in str(e), True)

u._allowInsecure = False
try:
	u.download(API, dest, "plain.apk")
	check("plain http is refused", False, True)
except u.UpdateError as e:
	check("plain http is refused", "secure (https)" in str(e), True)

server.shutdown()

# --- a check that could not run does not count as one --------------------------------------------
# The launch check used to write LAST_CHECK before it called the client, so a check that failed - the
# usual case when GitHub rate-limits the address - silenced the next six hours. Both screens now
# record a check only after it has answered, and only inside the guard that says it ran.
JAVA = os.path.join(HERE, "..", "src", "main", "java", "com", "irondonkey", "nvidiator")
for name in ("MainActivity.java", "UpdateActivity.java"):
	with open(os.path.join(JAVA, name), encoding="utf-8") as handle:
		text = handle.read()
	check(name + " records a check only after asking the client",
		text.index("Updater.check(") < text.index("Prefs.put(this, Updater.LAST_CHECK"), True)
	# The rule moved into LaunchGate when the error state joined it (25 December 2026): the screen
	# asks whether this answer means a check really ran, and the answer to that lives in one place.
	check(name + " and only when the answer says it ran",
		("UpdateAnswer.tryAgainLater" in text) or ("LaunchGate.stampsRun" in text), True)

# --- the handoff to Android's installer -----------------------------------------------------------
#
# On 30 December 2026 a phone was offered an update, downloaded it, and the installer said "There was
# a problem parsing the package" about a file that was the published APK byte for byte. The installer
# had taken the content URI and failed to read it. So the intent that carries the file is checked
# here, and both places that hand one over are checked to be using the same one.

def read_java(name):
	with open(os.path.join(JAVA, name), encoding="utf-8") as handle:
		return handle.read()


handoff = read_java("ApkHandoff.java")
check("the handoff sets the installer's type", "application/vnd.android.package-archive" in handoff, True)
check("it grants read on the intent", "FLAG_GRANT_READ_URI_PERMISSION" in handoff, True)
check("and carries the same URI in a clip, which is what a staged install needs",
	"ClipData.newRawUri" in handoff and "setClipData" in handoff, True)
check("the file behind it is the provider's", "ApkProvider.uriFor" in handoff, True)
for name in ("UpdateActivity.java", "UpdateDownloadService.java"):
	text = read_java(name)
	check(name + " hands over through the one builder", "ApkHandoff.intent(" in text, True)
	check(name + " does not build its own install intent",
		"new Intent(Intent.ACTION_VIEW)" in text, False)
provider = read_java("ApkProvider.java")
check("the provider answers the name and size an installer asks for",
	"OpenableColumns.DISPLAY_NAME" in provider and "OpenableColumns.SIZE" in provider, True)
check("and says when it is asked for a file and when it cannot find one",
	"APK-OPEN: " in provider, True)
# The update file must not live in the cache: on 31 December 2026 the app wrote it there, checked it,
# handed the installer a URI for it, and the installer was told the file did not exist. A cache is
# what the system trims when storage is tight.
check("the update file is kept out of the cache", "getCacheDir" not in provider, True)
check("it is kept in the app's own files", "getFilesDir" in provider, True)
# The app moves its base context to the device-protected area for direct boot, and on 31 December 2026
# the provider and the screen were handed contexts from different areas: the file went to
# /data/user/0 and the provider looked in /data/user_de/0, so the installer was told it did not exist.
check("and pinned to one storage area, so a writer and the provider cannot disagree",
	"createCredentialProtectedStorageContext" in provider, True)
check("and old ones are removed before a new one is written",
	"ApkProvider.clean(" in read_java("UpdateActivity.java") and
	"ApkProvider.clean(" in read_java("UpdateDownloadService.java"), True)

# --- the one guard a device check may lift, and only in a debug build -----------------------------
#
# The update screen refuses to install from a test run, because installing would replace the build
# under test. That guard hid a broken handoff for two releases, so a check needs a way past it - and a
# guard that can be lifted by an intent extra is exactly the thing that must not exist in a release.
# So the extra lives in a debug-only class, the release half of the same class is a constant false,
# and the call site is behind BuildConfig.DEBUG so the compiler removes it.

ROOT = os.path.join(HERE, "..")
MARK = "handofftest"


def read_src(*parts):
	with open(os.path.join(ROOT, *parts), encoding="utf-8") as handle:
		return handle.read()


debug_bypass = read_src("src", "debug", "java", "com", "irondonkey", "nvidiator", "TestBypass.java")
release_bypass = read_src("src", "release", "java", "com", "irondonkey", "nvidiator", "TestBypass.java")
activity = read_src("src", "main", "java", "com", "irondonkey", "nvidiator", "UpdateActivity.java")

check("the debug half reads the extra a check sends", MARK in debug_bypass, True)
check("the release half reads no extra at all",
	"getBooleanExtra" not in release_bypass and MARK not in release_bypass, True)
check("the release half answers false, so the branch cannot be taken",
	"return false;" in release_bypass, True)
check("the call site asks BuildConfig.DEBUG first, so a release build compiles it out",
	"BuildConfig.DEBUG && TestBypass.installAnyway(" in activity, True)
check("the update screen itself names no such extra",
	MARK not in activity and 'getBooleanExtra("install"' not in activity, True)
main_sources = []
for base, _dirs, files in os.walk(os.path.join(ROOT, "src", "main")):
	for name in files:
		if name.endswith(".java"):
			with open(os.path.join(base, name), encoding="utf-8", errors="replace") as handle:
				main_sources.append((name, handle.read()))
check("no main source carries the marker, so it cannot reach a release build",
	[name for name, text in main_sources if MARK in text], [])

print("%d failed" % fails)
sys.exit(1 if fails else 0)
