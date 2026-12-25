# Nvidiator Android: the app's own update check, against GitHub Releases for Eagalon/nvidiator.
#
# Four channels - stable, rc, beta, dev - and the install's own version decides which one it
# follows. Nothing is chosen at check time and nothing is a setting: the channel is baked into the
# build by the prerelease part of its version, so a beta build only ever sees beta, rc and stable
# builds, and a build whose version carries no channel marker is on stable. Each channel has its
# own signing key and its own update path, so a stable install can never be offered a dev build
# even by mistake. The scheme is written down in docs/update-channels.md, and the release tags have
# to match it.
#
# The Java side draws the screen; the fetching, the parsing and the comparing are here, so they
# can be tested on a computer.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.

import json
import os
import re
import urllib.error
import urllib.request

OWNER = "Eagalon"
REPO = "nvidiator"
API = "https://api.github.com/repos/%s/%s/releases?per_page=30" % (OWNER, REPO)

#: The channels, least to most adventurous. A build on one channel accepts releases from that
#: channel and every quieter one: dev sees everything, beta sees beta, rc and stable, rc sees rc and
#: stable, stable sees only stable. Each has its own signing key and its own update path on the
#: patch host, so the rule is enforced by the key as well as by this list.
CHANNELS = ("stable", "rc", "beta", "dev")

#: How a version's channel is spelled in its own version string, after the "-". "prerelease" is
#: still read as a release candidate: it is what the scheme called this channel before it had a
#: name of its own, and a tag written that way must keep working.
CHANNEL_TAGS = {
	"dev": "dev", "nightly": "dev",
	"beta": "beta",
	"rc": "rc", "pre": "rc", "preview": "rc", "alpha": "rc", "prerelease": "rc",
}

#: Where the update paths live, one directory per channel: <base>/<channel>/manifest.json. A stable
#: install reads the stable path and nothing else.
UPDATES_BASE = "https://ttbot.cinovasoft.com/nvidiator-updates"


def manifestUrl(channel, base=UPDATES_BASE):
	"""The patch manifest for one channel. One path per channel is what keeps the channels apart."""
	return "%s/%s/manifest.json" % (base.rstrip("/"), channel)

MAX_APK_BYTES = 200 * 1024 * 1024
_USER_AGENT = "Nvidiator-Android (update check)"
_allowInsecure = False

_VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+([0-9A-Za-z.-]+))?$")


class UpdateError(Exception):
	"""The check could not be made. The message is fit to show a person."""


class _HttpsOnly(urllib.request.HTTPRedirectHandler):
	def redirect_request(self, req, fp, code, msg, headers, newurl):
		if not _allowInsecure and not newurl.lower().startswith("https://"):
			raise UpdateError("The server tried to send the download to an unsafe address.")
		return super().redirect_request(req, fp, code, msg, headers, newurl)


def _opener():
	return urllib.request.build_opener(_HttpsOnly())


# --- versions ---------------------------------------------------------------------------------


def parseVersion(text):
	"""A version string as its parts, or None when it is not one.

	`0.2.1` is stable. `0.3.0-beta.2` is the second beta of 0.3.0. `+build.7` is build metadata:
	it never changes the order of two versions, and it is used only to tell two builds of the
	same version apart, which is what a rebuild is."""
	text = (text or "").strip()
	if text[:1] in ("v", "V"):
		text = text[1:]
	m = _VERSION.match(text)
	if not m:
		return None
	major, minor, patch, pre, meta = m.groups()
	build = 0
	if meta:
		b = re.search(r"build\.(\d+)", meta) or (re.match(r"^(\d+)$", meta) and re.match(r"^(\d+)$", meta))
		if b:
			build = int(b.group(1))
	return {
		"text": text,
		"core": (int(major), int(minor), int(patch)),
		"pre": [p for p in (pre or "").split(".") if p != ""],
		"build": build,
	}


def channelOf(text):
	"""The channel a version string belongs to. No prerelease part means stable."""
	v = parseVersion(text)
	if v is None or not v["pre"]:
		return "stable"
	return CHANNEL_TAGS.get(v["pre"][0].lower(), "rc")


def channelRank(channel):
	return CHANNELS.index(channel) if channel in CHANNELS else 0


def releaseChannel(tag, prerelease=False):
	"""The channel a published release is named by: its tag, or the flag when the tag names none.

	This is what a release is called when it is announced, and it is how the publish job decides
	which channel a release joins when its version carries no marker of its own. It is deliberately
	not what decides who is offered a build - `accepts` does that from the version marker alone. A
	pre-release flag that gates receipt would mean a pre-release build reached only the people
	following pre-releases, and since every release here is published as a pre-release unless
	stated otherwise, nothing would ever reach a stable install."""
	channel = channelOf(tag)
	v = parseVersion(tag)
	if v is not None and not v["pre"] and prerelease:
		channel = "rc"
	return channel


def accepts(installedChannel, channel):
	"""Whether an install on one channel may be offered a release from another.

	A build's channel is the marker in its version, and that is the only thing this looks at: an
	install takes builds from its own channel and the quieter ones below it, and never a louder one
	above it. So a stable install takes a stable build that GitHub happens to be showing as a
	pre-release, and refuses a dev build however that build is flagged. See
	docs/update-channels.md."""
	return channelRank(channel) <= channelRank(installedChannel)


def _comparePre(a, b):
	"""Semver's rule: a version with a prerelease part sorts before the same version without one."""
	if not a and not b:
		return 0
	if not a:
		return 1
	if not b:
		return -1
	for x, y in zip(a, b):
		xn, yn = x.isdigit(), y.isdigit()
		if xn and yn:
			if int(x) != int(y):
				return 1 if int(x) > int(y) else -1
		elif xn != yn:
			return -1 if xn else 1
		elif x != y:
			return 1 if x > y else -1
	if len(a) == len(b):
		return 0
	return 1 if len(a) > len(b) else -1


def compareVersions(a, b):
	"""-1, 0 or 1: a is older than, the same as, or newer than b."""
	va, vb = parseVersion(a), parseVersion(b)
	if va is None or vb is None:
		raise UpdateError("One of the versions could not be read.")
	if va["core"] != vb["core"]:
		return 1 if va["core"] > vb["core"] else -1
	c = _comparePre(va["pre"], vb["pre"])
	if c:
		return c
	if va["build"] != vb["build"]:
		return 1 if va["build"] > vb["build"] else -1
	return 0


def isNewer(candidate, installed):
	"""True only when the candidate really is a later build than the installed one, so a
	re-upload or the same build again is never offered as an update."""
	try:
		return compareVersions(candidate, installed) > 0
	except UpdateError:
		return False


# --- releases ---------------------------------------------------------------------------------


def _assetFor(assets, abi):
	"""The APK for this phone: its own ABI first, then the universal one, then any APK.
	Debug-signed builds are kept but marked, because they cannot be installed over a signed one
	and the person has to be told before they try."""
	apks = [a for a in assets if str(a.get("name", "")).lower().endswith(".apk")]
	if not apks:
		return None

	def score(a):
		name = str(a.get("name", "")).lower()
		own = 0 if (abi and abi.lower() in name) else 1
		universal = 0 if "universal" in name else 1
		debug = 1 if "debug-signed" in name else 0
		return (own, universal, debug)

	return sorted(apks, key=score)[0]


def pickRelease(releases, installedVersion, abi=""):
	"""The newest release this install may be offered, or None.

	Skips drafts, versions it cannot read, releases with no APK, releases on a channel this
	install does not follow, and anything that is not newer than what is installed."""
	installedChannel = channelOf(installedVersion)
	best = None
	for rel in releases if isinstance(releases, list) else []:
		if not isinstance(rel, dict) or rel.get("draft"):
			continue
		tag = str(rel.get("tag_name") or "")
		v = parseVersion(tag)
		if v is None:
			continue
		# The version marker is the channel. The pre-release flag is not consulted here: it decides
		# how a release is announced, not who is offered it.
		channel = channelOf(tag)
		if not accepts(installedChannel, channel):
			continue
		asset = _assetFor(rel.get("assets") or [], abi)
		if asset is None:
			continue
		if not isNewer(v["text"], installedVersion):
			continue
		if best is None or compareVersions(v["text"], best["version"]) > 0:
			best = {
				"version": v["text"],
				"tag": tag,
				"channel": channel,
				"name": str(rel.get("name") or tag),
				"notes": str(rel.get("body") or "")[:4000],
				"url": str(asset.get("browser_download_url") or ""),
				"asset": str(asset.get("name") or ""),
				"size": int(asset.get("size") or 0),
				"published": str(rel.get("published_at") or ""),
				"debugSigned": "debug-signed" in str(asset.get("name", "")).lower(),
			}
	return best


def _get(url, timeout=30):
	if not _allowInsecure and not url.lower().startswith("https://"):
		raise UpdateError("Updates are only fetched from a secure (https) address.")
	req = urllib.request.Request(url, headers={
		"User-Agent": _USER_AGENT,
		"Accept": "application/vnd.github+json",
	})
	try:
		return _opener().open(req, timeout=timeout)
	except urllib.error.HTTPError as e:
		if e.code == 404:
			raise UpdateError("No releases were found for this app.") from e
		if e.code == 403:
			raise UpdateError("GitHub refused the update check for now. Try again later.") from e
		raise UpdateError("GitHub answered with error %d." % e.code) from e
	except (urllib.error.URLError, OSError, TimeoutError) as e:
		raise UpdateError("Could not reach GitHub. Check your internet connection.") from e


def check(installedVersion, abi="", api=API):
	"""The update this install may be offered, or None. Raises UpdateError."""
	with _get(api) as r:
		raw = r.read(2 * 1024 * 1024).decode("utf-8", "replace")
	try:
		releases = json.loads(raw)
	except ValueError as e:
		raise UpdateError("GitHub sent a list of releases the app could not read.") from e
	return pickRelease(releases, installedVersion, abi)


def download(url, destDir, name="update.apk", timeout=120):
	"""Downloads an APK into destDir. Returns its path. HTTPS only, and capped, so a wrong or
	hostile answer cannot fill the phone."""
	if not _allowInsecure and not url.lower().startswith("https://"):
		raise UpdateError("Updates are only downloaded from a secure (https) address.")
	os.makedirs(destDir, exist_ok=True)
	path = os.path.join(destDir, re.sub(r"[^\w.-]", "_", name) or "update.apk")
	total = 0
	try:
		with _get(url, timeout=timeout) as r, open(path, "wb") as out:
			while True:
				chunk = r.read(65536)
				if not chunk:
					break
				total += len(chunk)
				if total > MAX_APK_BYTES:
					raise UpdateError("The download is too big to be this app.")
				out.write(chunk)
	except BaseException:
		try:
			os.remove(path)
		except OSError:
			pass
		raise
	if total == 0:
		try:
			os.remove(path)
		except OSError:
			pass
		raise UpdateError("The download was empty, so it was not installed.")
	return path


# --- for the Java side: never raise, always JSON ----------------------------------------------


def allowInsecure() -> str:
	"""Lets this process talk to a plain-http feed. Only a debug build calls this, and only when
	it was started with a feed it was given; the real check is https-only and stays that way."""
	global _allowInsecure
	_allowInsecure = True
	return "true"


def checkJson(installedVersion, abi="", api=API) -> str:
	"""check, as {"available": bool, ...} or {"error": message}."""
	try:
		found = check(installedVersion, abi, api)
	except UpdateError as e:
		return json.dumps({"error": str(e)})
	except Exception:
		return json.dumps({"error": "The update check failed."})
	if found is None:
		return json.dumps({"available": False, "channel": channelOf(installedVersion)})
	found["available"] = True
	return json.dumps(found)


def downloadJson(url, destDir, name="update.apk") -> str:
	"""download, as {"path": file, "bytes": n} or {"error": message}."""
	try:
		path = download(url, destDir, name)
		return json.dumps({"path": path, "bytes": os.path.getsize(path)})
	except UpdateError as e:
		return json.dumps({"error": str(e)})
	except Exception:
		return json.dumps({"error": "The download failed."})
