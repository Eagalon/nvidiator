# Nvidiator Android: the app's side of patch updates.
#
# A phone on a published build downloads a patch built from that exact APK, applies it to its own
# installed APK, and installs the result - a few MB instead of 120 MB. Nothing here trusts the
# patch: the base it was built from has to be the build that is installed, the patch has to be the
# one the manifest named (sha256), and the APK that comes out has to hash to the sha256 in the
# patch. The Java side then checks that the signature is the one this app is signed with, and only
# then offers it to the installer. Any doubt at all means the full download: a patch that cannot be
# proved is never installed.
#
# The format is written down in tools/make_patch.py, which builds the other end of it.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.

import hashlib
import json
import os
import re
import struct
import urllib.error
import urllib.request
import zlib

from . import updateClient

MAGIC = b"NVPATCH1"
FORMAT = 1
COPY = 0x01
ADD = 0x02

#: Where the release step publishes the manifests: one path per channel, so an install only ever
#: reads the patches for the channel it is on. A debug build can be pointed elsewhere.
MANIFEST_BASE = updateClient.UPDATES_BASE

#: A patch bigger than this is not a patch: the full APK is simpler and no larger.
MAX_PATCH_BYTES = 64 * 1024 * 1024
_CHUNK = 1 << 20
_USER_AGENT = "Nvidiator-Android (patch update)"


class PatchError(Exception):
	"""The patch could not be used. The message is fit to show a person, and the caller falls back
	to the full download."""


# --- the manifest ------------------------------------------------------------------------------


def _open(url, timeout=30):
	if not url.lower().startswith("https://") and not updateClient._allowInsecure:
		raise PatchError("Patches are only fetched from a secure (https) address.")
	req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
	try:
		return updateClient._opener().open(req, timeout=timeout)
	except urllib.error.HTTPError as e:
		if e.code == 404:
			return None
		raise PatchError("The patch list answered with error %d." % e.code) from e
	except (urllib.error.URLError, OSError, TimeoutError) as e:
		raise PatchError("Could not reach the patch list.") from e


def manifestUrl(channel, base=MANIFEST_BASE):
	"""The manifest for one channel. There is no fallback to another channel's path, on purpose."""
	return updateClient.manifestUrl(channel, base)


def fetchManifest(url=None):
	"""The manifest, or None when there is none.

	A missing manifest is not an error: it means no patches have been published, and the update
	goes ahead as a full download."""
	answer = _open(url or manifestUrl("stable"))
	if answer is None:
		return None
	with answer:
		raw = answer.read(2 * 1024 * 1024)
	if not raw.strip():
		return None
	try:
		manifest = json.loads(raw.decode("utf-8", "replace"))
	except ValueError as e:
		raise PatchError("The patch list could not be read.") from e
	if not isinstance(manifest, dict) or manifest.get("format") != 1:
		raise PatchError("The patch list is a version this app does not understand.")
	return manifest


def pickPatch(manifest, installedVersion, abi, resultVersion):
	"""The patch that takes this install to resultVersion, or None.

	The base has to be the version that is installed, exactly: a patch built against another build
	produces bytes that are not the published APK, and this is the check that stops that from being
	tried. The ABI has to match too, because an arm64 APK and an x86_64 APK are different files."""
	if not manifest:
		return None
	for entry in manifest.get("patches") or []:
		if not isinstance(entry, dict):
			continue
		if str(entry.get("base") or "") != installedVersion:
			continue
		if str(entry.get("result") or "") != resultVersion:
			continue
		if str(entry.get("abi") or "") != abi:
			continue
		if not entry.get("url") or not entry.get("sha256") or not entry.get("resultSha256"):
			continue
		return entry
	return None


# --- downloading and applying ------------------------------------------------------------------


def _sha256File(path):
	h = hashlib.sha256()
	with open(path, "rb") as f:
		while True:
			chunk = f.read(_CHUNK)
			if not chunk:
				break
			h.update(chunk)
	return h.hexdigest()


def downloadPatch(url, destDir, name):
	"""Fetches a patch into destDir. Returns its path. HTTPS only, capped, and removed on failure."""
	answer = _open(url, timeout=120)
	if answer is None:
		raise PatchError("The patch is not there any more.")
	os.makedirs(destDir, exist_ok=True)
	path = os.path.join(destDir, re.sub(r"[^\w.-]", "_", name or "update.patch"))
	total = 0
	try:
		with answer, open(path, "wb") as out:
			while True:
				chunk = answer.read(65536)
				if not chunk:
					break
				total += len(chunk)
				if total > MAX_PATCH_BYTES:
					raise PatchError("The patch is too big to be a patch.")
				out.write(chunk)
		if total == 0:
			raise PatchError("The patch was empty.")
	except BaseException:
		_remove(path)
		raise
	return path


def applyPatch(basePath, patchPath, outPath):
	"""Rebuilds the new APK from the installed one. Returns {"bytes", "sha256"}.

	Streams both ways: the patch is read op by op, a copy seeks in the installed APK and writes what
	it finds, an add inflates a deflated run. Memory stays at one chunk. The result is removed if
	anything at all is wrong, so a half-built APK is never left where an installer could reach it."""
	with open(patchPath, "rb") as patch:
		head = patch.read(8)
		if head != MAGIC:
			raise PatchError("This is not a patch this app understands.")
		fmt, = struct.unpack(">I", patch.read(4))
		if fmt != FORMAT:
			raise PatchError("This patch is a newer format than this app knows.")
		baseSha = patch.read(32).hex()
		resultSha = patch.read(32).hex()
		resultLength, = struct.unpack(">Q", patch.read(8))
		if _sha256File(basePath) != baseSha:
			raise PatchError("This patch was built for a different build of the app.")
		written = 0
		h = hashlib.sha256()
		try:
			with open(basePath, "rb") as base, open(outPath, "wb") as out:
				while True:
					tag = patch.read(1)
					if not tag:
						break
					if tag == bytes([COPY]):
						offset, length = struct.unpack(">QI", patch.read(12))
						if offset + length > os.path.getsize(basePath):
							raise PatchError("The patch asks for bytes the installed app does not have.")
						base.seek(offset)
						left = length
						while left > 0:
							chunk = base.read(min(_CHUNK, left))
							if not chunk:
								raise PatchError("The installed app ended early.")
							out.write(chunk)
							h.update(chunk)
							written += len(chunk)
							left -= len(chunk)
					elif tag == bytes([ADD]):
						rawLength, compLength = struct.unpack(">II", patch.read(8))
						if compLength > MAX_PATCH_BYTES:
							raise PatchError("The patch is malformed.")
						d = zlib.decompressobj(-15)
						left = compLength
						got = 0
						while left > 0:
							chunk = patch.read(min(65536, left))
							if not chunk:
								raise PatchError("The patch ended in the middle of a run.")
							left -= len(chunk)
							plain = d.decompress(chunk)
							if plain:
								out.write(plain)
								h.update(plain)
								got += len(plain)
								written += len(plain)
						plain = d.flush()
						if plain:
							out.write(plain)
							h.update(plain)
							got += len(plain)
							written += len(plain)
						if got != rawLength:
							raise PatchError("A run in the patch did not add up.")
					else:
						raise PatchError("The patch has a step this app does not understand.")
					if written > resultLength:
						raise PatchError("The patch produced more than it said it would.")
		except PatchError:
			_remove(outPath)
			raise
		except (zlib.error, struct.error, OSError) as e:
			# A damaged patch fails inside a deflate run or a struct read rather than at the
			# checksum. Either way it is refused, and the half-built file goes.
			_remove(outPath)
			raise PatchError("The patch is damaged and could not be applied.") from e
		except BaseException:
			_remove(outPath)
			raise
	if written != resultLength:
		_remove(outPath)
		raise PatchError("The patch produced %d bytes, not the %d it said it would." % (written, resultLength))
	got = _sha256File(outPath)
	if got != resultSha:
		_remove(outPath)
		raise PatchError("The rebuilt APK is not the one that was published.")
	return {"bytes": written, "sha256": got}


def _remove(path):
	try:
		os.remove(path)
	except OSError:
		pass


# --- for the Java side: never raise, always JSON ------------------------------------------------


def patchJson(installedVersion, abi, basePath, destDir, resultVersion, channel, manifestBase=MANIFEST_BASE) -> str:
	"""Tries to produce the new APK from the installed one.

	{"patched": path, "bytes": n, "from": base, "patchBytes": n} on success, or {"fallback": reason}
	- which is a normal answer, not a failure: the caller then downloads the whole APK."""
	try:
		manifest = fetchManifest(manifestUrl(channel, manifestBase))
		entry = pickPatch(manifest, installedVersion, abi, resultVersion)
		if entry is None:
			return json.dumps({"fallback": "no patch for this build"})
		patchPath = downloadPatch(entry["url"], destDir, str(entry.get("name") or "update.patch"))
		patchBytes = os.path.getsize(patchPath)
		if _sha256File(patchPath) != str(entry["sha256"]):
			_remove(patchPath)
			return json.dumps({"fallback": "the patch did not match its checksum"})
		outPath = os.path.join(destDir, "update-patched.apk")
		_remove(outPath)
		result = applyPatch(basePath, patchPath, outPath)
		_remove(patchPath)
		# Two independent statements of what the APK should be: the one inside the patch, which
		# applyPatch has already checked, and the one in the manifest, which is what the release
		# published. Both have to agree with the file that was built.
		if str(entry.get("resultSha256") or "") != result["sha256"]:
			_remove(outPath)
			return json.dumps({"fallback": "the rebuilt APK is not the published one"})
		return json.dumps({
			"patched": outPath,
			"bytes": result["bytes"],
			"sha256": result["sha256"],
			"from": str(entry.get("base") or ""),
			"patchBytes": patchBytes,
		})
	except PatchError as e:
		return json.dumps({"fallback": str(e)})
	except Exception:
		return json.dumps({"fallback": "the patch could not be used"})
