# Nvidiator Android: a client for NV Access's online Add-on Store, the same catalogue NVDA's own
# Add-on Store reads (https://nvaccess.org/addonStore/<language>/<channel>/<api version>.json).
# It fetches the catalogue, keeps a copy for offline use, searches it, and downloads a package,
# checking its SHA-256 against the catalogue before Nvidiator installs it.
# The Java side only shows the screens; everything that touches the network is here, so it can be
# tested on a computer.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.

import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.request

from . import addonSupport

BASE_URL = "https://nvaccess.org/addonStore"
CHANNEL = "all"
API_VERSION = "latest"
#: NVDA refreshes its copy after six hours.
CACHE_SECONDS = 6 * 3600
MAX_PACKAGE_BYTES = 200 * 1024 * 1024
_USER_AGENT = "Nvidiator-Android (unofficial NVDA add-on client)"
#: Tests turn this on to talk to a local server. Real use is HTTPS only.
_allowInsecure = False

_catalogue: list = []
_catalogueInfo: dict = {}


class StoreError(Exception):
	"""Something went wrong talking to the store. The message is fit to show a person."""


class _HttpsOnly(urllib.request.HTTPRedirectHandler):
	def redirect_request(self, req, fp, code, msg, headers, newurl):
		if not _allowInsecure and not newurl.lower().startswith("https://"):
			raise StoreError("The server tried to send the download to an unsafe address.")
		return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(url: str, timeout: int = 30):
	if not _allowInsecure and not url.lower().startswith("https://"):
		raise StoreError("Only secure (https) addresses are allowed.")
	opener = urllib.request.build_opener(_HttpsOnly())
	req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT, "Accept-Encoding": "identity"})
	try:
		return opener.open(req, timeout=timeout)
	except urllib.error.HTTPError as e:
		raise StoreError("The store answered with error %d." % e.code) from e
	except (urllib.error.URLError, OSError, TimeoutError) as e:
		raise StoreError("Could not reach the store. Check your internet connection.") from e


# --- catalogue --------------------------------------------------------------------------------


def _text(value, lang: str = "en") -> str:
	"""Catalogue text may be plain or a dictionary of languages."""
	if isinstance(value, dict):
		for k in (lang, lang.split("_")[0], "en"):
			if value.get(k):
				return str(value[k])
		return str(next(iter(value.values()), ""))
	return "" if value is None else str(value)


def _versionTuple(item: dict):
	n = item.get("addonVersionNumber")
	if isinstance(n, dict):
		return (int(n.get("major", 0) or 0), int(n.get("minor", 0) or 0), int(n.get("patch", 0) or 0))
	if isinstance(n, (list, tuple)) and len(n) >= 3:
		return tuple(int(x) for x in n[:3])
	nums = re.findall(r"\d+", str(item.get("addonVersionName", "")))
	return tuple(int(x) for x in (nums + ["0", "0", "0"])[:3])


def _normalise(raw, lang: str) -> list:
	"""Turns the store's JSON into a flat list: one entry per add-on and channel, newest version."""
	if isinstance(raw, dict):
		raw = raw.get("addons") or raw.get("data") or list(raw.values())
	best = {}
	for item in raw if isinstance(raw, list) else []:
		if not isinstance(item, dict):
			continue
		addonId = item.get("addonId") or item.get("name")
		url = item.get("URL") or item.get("url")
		if not addonId or not url:
			continue
		channel = str(item.get("channel", "stable"))
		entry = {
			"id": str(addonId),
			"name": _text(item.get("displayName"), lang) or str(addonId),
			"description": _text(item.get("description"), lang),
			"publisher": _text(item.get("publisher"), lang),
			"version": str(item.get("addonVersionName") or ".".join(str(x) for x in _versionTuple(item))),
			"channel": channel,
			"url": str(url),
			"sha256": str(item.get("sha256", "")).lower(),
			"homepage": str(item.get("homepage") or ""),
			"license": str(item.get("license") or ""),
			"submitted": _int(item.get("submissionTime")),
			"minNVDA": _verText(item.get("minNVDAVersion")),
			"lastTested": _verText(item.get("lastTestedVersion")),
			"_v": _versionTuple(item),
		}
		key = (entry["id"], channel)
		if key not in best or entry["_v"] > best[key]["_v"]:
			best[key] = entry
	out = list(best.values())
	for e in out:
		del e["_v"]
	out.sort(key=lambda e: (e["name"].casefold(), e["channel"]))
	return out


def _int(v) -> int:
	try:
		return int(v or 0)
	except (TypeError, ValueError):
		return 0


def _verText(v) -> str:
	if isinstance(v, dict):
		return "%s.%s.%s" % (v.get("major", 0), v.get("minor", 0), v.get("patch", 0))
	return str(v or "")


def _verTuple(text: str):
	try:
		return tuple(int(x) for x in (text or "0.0.0").split(".")[:3])
	except ValueError:
		return (0, 0, 0)


def isCompatible(e: dict) -> bool:
	"""NVDA's rule (addonHandler.addonVersionCheck): the add-on needs no newer NVDA than this
	one, and was tested with an API version this one still accepts."""
	try:
		import addonAPIVersion
		cur, back = addonAPIVersion.CURRENT, addonAPIVersion.BACK_COMPAT_TO
	except Exception:
		cur = back = (2025, 1, 0)
	minV = _verTuple(e.get("minNVDA"))
	last = _verTuple(e.get("lastTested"))
	return minV <= tuple(cur) and (last == (0, 0, 0) or last >= tuple(back))


#: Categories for the store's filter. NV Access's catalogue has no category field, so each
#: add-on is placed by words in its name and description (an add-on can be in several).
CATEGORIES = [
	("sounds", "Sounds and audio", ("sound", "audio", "chime", "beep", "tone", "music", "volume", "earcon", "play")),
	("speech", "Speech and voices", ("speech", "voice", "synth", "tts", "speak", "pronunc", "dictionar", "punctuation", "symbol")),
	("braille", "Braille", ("braille",)),
	("weather", "Weather, time and date", ("weather", "clock", "time", "date", "calendar", "alarm", "timer")),
	("translate", "Translation and language", ("translat", "language", "ocr")),
	("web", "Web and browsers", ("web", "browser", "chrome", "firefox", "edge", "html", "youtube", "wiki")),
	("office", "Office and text", ("word", "excel", "office", "text", "document", "clipboard", "spell", "editor")),
	("navigation", "Navigation and objects", ("navigat", "object", "focus", "review", "cursor", "mouse")),
	("system", "System and utilities", ("battery", "system", "resource", "monitor", "update", "tool", "utility", "window", "process")),
	("games", "Games and fun", ("game", "fun", "joke", "emoji", "emoticon")),
	("development", "Add-on development", ("develop", "debug", "python", "console", "programm", "code")),
]


def categoriesOf(e: dict) -> list:
	hay = (e.get("name", "") + " " + e.get("id", "") + " " + e.get("description", "")).casefold()
	return [key for key, _label, words in CATEGORIES if any(w in hay for w in words)] or ["other"]


def categoriesJson() -> str:
	"""The category list for the filter, with how many add-ons are in each."""
	counts = {}
	for e in _catalogue:
		for c in categoriesOf(e):
			counts[c] = counts.get(c, 0) + 1
	out = [{"key": k, "label": label, "count": counts.get(k, 0)} for k, label, _w in CATEGORIES]
	out.append({"key": "other", "label": "Other", "count": counts.get("other", 0)})
	return json.dumps(out)


def _cacheFile(cacheDir: str, lang: str) -> str:
	return os.path.join(cacheDir, "catalogue-%s.json" % re.sub(r"[^\w-]", "_", lang))


def _langCandidates(lang: str) -> list:
	lang = (lang or "en").replace("-", "_")
	out = [lang]
	if "_" in lang:
		out.append(lang.split("_")[0])
	if "en" not in out:
		out.append("en")
	return out


def loadCatalogue(cacheDir: str, lang: str = "en", force: bool = False, snapshot: str = "") -> str:
	"""Loads the catalogue: from the network when the copy is older than six hours (or force), else
	from the saved copy. If the network fails and an older copy exists, that is used and the answer
	says so. If there is no saved copy at all, the snapshot that shipped in the APK is used, and the
	answer says "bundled". Returns JSON: {"count": n, "source": "network" | "cache" | "old cache" |
	"bundled"}. Raises StoreError when there is nothing to show at all."""
	global _catalogue, _catalogueInfo
	os.makedirs(cacheDir, exist_ok=True)
	path = _cacheFile(cacheDir, lang)
	saved = None
	try:
		with open(path, encoding="utf-8") as f:
			saved = json.load(f)
	except (OSError, ValueError):
		saved = None
	fresh = saved is not None and time.time() - saved.get("fetched", 0) < CACHE_SECONDS
	if saved is not None and fresh and not force:
		_catalogue = saved["addons"]
		_catalogueInfo = {"count": len(_catalogue), "source": "cache"}
		return json.dumps(_catalogueInfo)
	lastError = None
	for candidate in _langCandidates(lang):
		url = "%s/%s/%s/%s.json" % (BASE_URL, candidate, CHANNEL, API_VERSION)
		try:
			with _open(url) as r:
				raw = json.loads(r.read().decode("utf-8"))
		except StoreError as e:
			lastError = e
			continue
		except ValueError as e:
			lastError = StoreError("The store sent data Nvidiator could not read.")
			continue
		addons = _normalise(raw, lang)
		if not addons:
			lastError = StoreError("The store has no add-ons for this language.")
			continue
		try:
			tmp = path + ".tmp"
			with open(tmp, "w", encoding="utf-8") as f:
				json.dump({"fetched": time.time(), "language": candidate, "addons": addons}, f)
			os.replace(tmp, path)
		except OSError:
			pass
		_catalogue = addons
		_catalogueInfo = {"count": len(addons), "source": "network"}
		return json.dumps(_catalogueInfo)
	if saved is not None:
		_catalogue = saved["addons"]
		_catalogueInfo = {"count": len(_catalogue), "source": "old cache"}
		return json.dumps(_catalogueInfo)
	# Nothing saved and no network. The APK carries a copy of the catalogue for exactly this: a
	# first run on a phone with no connection, where an empty list would be the only thing the
	# person met. It is a copy, so the answer says so and the screen says so.
	if snapshot and os.path.isfile(snapshot):
		try:
			with open(snapshot, encoding="utf-8") as f:
				bundled = json.load(f)
		except (OSError, ValueError):
			bundled = None
		if bundled:
			_catalogue = bundled
			_catalogueInfo = {"count": len(_catalogue), "source": "bundled"}
			return json.dumps(_catalogueInfo)
	raise lastError or StoreError("Could not load the add-on list.")


def search(query: str = "", includePrerelease: bool = False, offset: int = 0, limit: int = 40,
		channel: str = "", category: str = "", sort: str = "name", includeIncompatible: bool = True) -> str:
	"""Finds add-ons whose name, id, description or publisher contain every word of the query.
	channel: "stable", "beta", "dev" or "all" (NVDA's channel filter); when empty, stable only
	unless includePrerelease (the older call). category: a key of CATEGORIES, or empty for all.
	sort: "name", "newest" (last submitted first), "oldest", "publisher". includeIncompatible:
	NVDA's "Include incompatible add-ons". Every add-on whose modules are missing still runs with
	stand-ins, so it is marked "partial". Returns JSON {"total": n, "items": [...]}."""
	words = [w for w in re.split(r"\s+", (query or "").casefold().strip()) if w]
	ch = (channel or "").lower()
	if not ch:
		ch = "all" if includePrerelease else "stable"
	hits = []
	for e in _catalogue:
		if ch != "all" and e["channel"] != ch:
			continue
		compatible = isCompatible(e)
		if not includeIncompatible and not compatible:
			continue
		if category and category not in categoriesOf(e):
			continue
		# The snapshot that ships in the APK carries no descriptions, so every field here is
		# optional: a search over the bundled copy still works, it just has less to match on.
		hay = " ".join((e.get("name", ""), e.get("id", ""), e.get("description", ""), e.get("publisher", ""))).casefold()
		if all(w in hay for w in words):
			hits.append((e, compatible))
	if sort == "newest":
		hits.sort(key=lambda h: -h[0].get("submitted", 0))
	elif sort == "oldest":
		hits.sort(key=lambda h: h[0].get("submitted", 0))
	elif sort == "publisher":
		hits.sort(key=lambda h: (h[0]["publisher"].casefold(), h[0]["name"].casefold()))
	else:
		hits.sort(key=lambda h: (h[0]["name"].casefold(), h[0]["channel"]))
	items = []
	for e, compatible in hits[max(offset, 0): max(offset, 0) + limit]:
		item = {k: e.get(k, "") for k in ("id", "name", "version", "channel", "publisher", "description")}
		item["support"] = addonSupport.status(e["id"], e["channel"]) or "partial"
		item["compatible"] = compatible
		item["minNVDA"] = e.get("minNVDA", "")
		item["lastTested"] = e.get("lastTested", "")
		item["submitted"] = e.get("submitted", 0)
		items.append(item)
	return json.dumps({"total": len(hits), "items": items})


#: "Suggested" in the online list. Picked by the user: navSounds (Navigation Sound Effects) and
#: weatherReport. The rest each loaded, and their settings panels opened, in the 2.1 computer
#: test (tests/test_v21.py). Nothing else is marked Suggested.
SUGGESTED = ["advanced_audio_themes", "audioManager", "controlUsageAssistant", "navSounds", "weatherReport", "Weather_Plus", "accessWeather",
	"weatherChecker", "wikiFusion", "emoticons", "phoneticPunctuation", "speechHistory",
	"resourceMonitor", "reportSymbols", "dayOfTheWeek", "clock", "batteryChime", "wordCount",
	"objPad", "instantTranslate", "clipspeak", "toneMaster", "NVDABatteryReport", "Battery_Check"]


def suggested() -> str:
	"""The Suggested add-ons that are in the catalogue (stable channel), same shape as search."""
	items = []
	for want in SUGGESTED:
		for e in _catalogue:
			if e["id"] == want and e["channel"] == "stable":
				item = {k: e.get(k, "") for k in ("id", "name", "version", "channel", "publisher", "description")}
				item["support"] = addonSupport.status(e["id"], e["channel"]) or "partial"
				items.append(item)
				break
	return json.dumps({"total": len(items), "items": items})


def find(addonId: str, channel: str):
	for e in _catalogue:
		if e["id"] == addonId and e["channel"] == channel:
			return e
	return None


def _versionKey(version):
	"""A sortable key for a version string: 2026.11.0 sorts after 2026.4.5, numbers by value."""
	key = []
	for part in re.findall(r"\d+|[A-Za-z]+", str(version)):
		if part.isdigit():
			key.append((0, int(part), ""))
		else:
			key.append((1, 0, part.lower()))
	return key


def _isNewer(new, old):
	"""True when `new` really is a later version than `old`. Anything that cannot be read as a
	version is never called an update, so an add-on is not asked to "update" to a re-upload."""
	kn, ko = _versionKey(new), _versionKey(old)
	if not kn or not ko:
		return False
	return kn > ko


_ignoreFile = None


def setIgnoreFile(path):
	global _ignoreFile
	_ignoreFile = path


def _loadIgnored():
	try:
		with open(_ignoreFile, encoding="utf-8") as f:
			return json.load(f)
	except Exception:
		return {}


def ignoreUpdate(name, version, forever=False):
	"""Remembers "Don't show again". Per add-on and per version: a still newer version asks
	again. With forever=True the add-on is never offered again."""
	if not _ignoreFile:
		return False
	data = _loadIgnored()
	data[str(name)] = "*" if forever else str(version)
	try:
		os.makedirs(os.path.dirname(_ignoreFile), exist_ok=True)
		with open(_ignoreFile, "w", encoding="utf-8") as f:
			json.dump(data, f)
		return True
	except Exception:
		return False


def clearIgnored():
	if _ignoreFile and os.path.exists(_ignoreFile):
		os.remove(_ignoreFile)


def checkUpdates(installed, lang="en", includeIgnored=False):
	"""Installed add-ons that have a later version in the loaded catalogue. `installed` is a
	list of {"name": manifest name, "version": installed version}. Returns a JSON list of
	{"name", "summary", "installedVersion", "newVersion", "addonId", "channel"}, newest stable
	first; beta or dev updates are offered when nothing stable is newer."""
	byId = {}
	for e in _catalogue:
		known = byId.get(e["id"])
		if known is None or _versionKey(e["version"]) > _versionKey(known["version"]):
			byId[e["id"]] = e
	out = []
	for item in installed:
		name = str(item.get("name", ""))
		installedVersion = str(item.get("version", ""))
		entry = byId.get(name)
		if entry is None:
			continue
		ignored = _loadIgnored().get(name) if not includeIgnored else None
		if ignored is not None and (ignored == "*" or ignored == str(entry["version"]) or not _isNewer(entry["version"], ignored)):
			continue
		if _isNewer(entry["version"], installedVersion):
			out.append({
				"name": entry["name"],
				"summary": entry.get("summary") or entry["name"],
				"installedVersion": installedVersion,
				"newVersion": entry["version"],
				"addonId": entry["id"],
				"channel": entry["channel"],
			})
	return json.dumps(out)


# --- download ----------------------------------------------------------------------------------


def download(addonId: str, channel: str, destDir: str) -> str:
	"""Downloads a package from the catalogue into destDir and checks its SHA-256. Returns the file
	path. A package whose checksum does not match is deleted and refused. Any add-on in the
	catalogue may be installed: modules it needs that Android lacks become stand-ins."""
	entry = find(addonId, channel)
	if entry is None:
		raise StoreError("That add-on is not in the list any more.")
	if not entry["sha256"]:
		raise StoreError("The store gives no checksum for this add-on, so Nvidiator will not install it.")
	os.makedirs(destDir, exist_ok=True)
	path = os.path.join(destDir, re.sub(r"[^\w.-]", "_", entry["id"]) + ".nvda-addon")
	digest = hashlib.sha256()
	total = 0
	try:
		with _open(entry["url"], timeout=60) as r, open(path, "wb") as out:
			while True:
				chunk = r.read(65536)
				if not chunk:
					break
				total += len(chunk)
				if total > MAX_PACKAGE_BYTES:
					raise StoreError("The package is too big.")
				digest.update(chunk)
				out.write(chunk)
	except BaseException:
		try:
			os.remove(path)
		except OSError:
			pass
		raise
	if digest.hexdigest().lower() != entry["sha256"]:
		os.remove(path)
		raise StoreError("The download is damaged or has been changed, so it was not installed.")
	return path


# --- for the Java side: never raise, always JSON ----------------------------------------------


def loadCatalogueJson(cacheDir: str, lang: str = "en", force: bool = False, snapshot: str = "") -> str:
	"""loadCatalogue, with a StoreError turned into {"error": message}."""
	try:
		return loadCatalogue(cacheDir, lang, force, snapshot)
	except StoreError as e:
		return json.dumps({"error": str(e)})
	except Exception:
		return json.dumps({"error": "Could not load the add-on list."})


def downloadJson(addonId: str, channel: str, destDir: str) -> str:
	"""download, as {"path": file} or {"error": message}."""
	try:
		return json.dumps({"path": download(addonId, channel, destDir)})
	except StoreError as e:
		return json.dumps({"error": str(e)})
	except Exception:
		return json.dumps({"error": "The download failed."})
