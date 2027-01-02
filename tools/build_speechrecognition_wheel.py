#!/usr/bin/env python3
"""Build the SpeechRecognition wheel this repository ships, with the parts Android cannot use cut out.

Why this exists. SpeechRecognition 3.11.0 carries three things an Android phone can never use:

  pocketsphinx-data/    38 MB of acoustic model and language model for the PocketSphinx decoder.
                        `recognize_sphinx` does `from pocketsphinx import ...`, and Chaquopy's
                        package index for the Python version this app targets has no pocketsphinx,
                        vosk or whisper at all, so nothing in the APK can load these models.
  flac-linux-x86        Two x86 Linux binaries. `get_flac_converter` in audio.py picks one of them
  flac-linux-x86_64     only when platform.machine() is i686/i786/x86 or x86_64/AMD64. On a phone
                        that is aarch64, which matches no branch and raises "FLAC conversion utility
                        not available"; on the x86_64 emulator it picks the glibc binary, which
                        cannot exec on Android. The Google methods need FLAC and so cannot work on
                        Android either way.
  flac-mac              A macOS binary and a Windows one. Same reasoning, one platform further away.
  flac-win32.exe

Together that is 43.4 MB of the package's 44.6 MB. What is left - the module and its recognizers -
is what an add-on importing speech_recognition actually uses: the WAV-based cloud methods (wit,
azure, bing, houndify, amazon, tensorflow) with the add-on's own key.

The version is 3.11.0.post1, a local post-release of 3.11.0. That is not decoration: it is how pip
is made to take this file rather than the identical 3.11.0 from the index, with no ambiguity about
which of two equal versions wins. `pip { options "--find-links", "$projectDir/wheels" }` in
build.gradle is what points pip here.

Run:  python3 tools/build_speechrecognition_wheel.py --sdist /path/to/speechrecognition-3.11.0.tar.gz
"""
import argparse
import base64
import hashlib
import os
import sys
import tarfile
import zipfile

UPSTREAM = "3.11.0"
VERSION = "3.11.0.post1"
SDIST_SHA256 = "a5ecc0bb61d7d9bf0ca70427cd4fea07c38e26c647b5577137596033677b5f34"

#: Paths inside the package that are dropped, and the reason, for the record this script prints.
DROPPED = {
	"pocketsphinx-data/": "the PocketSphinx models, and no Android build of the decoder that reads them",
	"flac-linux-x86": "an x86 Linux binary, and a phone is aarch64",
	"flac-linux-x86_64": "an x86_64 Linux binary, which cannot exec on Android",
	"flac-mac": "a macOS binary",
	"flac-win32.exe": "a Windows binary",
}

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WHEELS = os.path.join(ROOT, "wheels")
WHEEL_NAME = "speechrecognition-%s-py3-none-any.whl" % VERSION
DIST_INFO = "speechrecognition-%s.dist-info" % VERSION


def dropped(name):
	"""True when this path is one of the parts Android cannot use.

	The keys are relative to the package directory, and the names arriving here are relative to the
	sdist root, so speech_recognition/ comes off first.
	"""
	if name.startswith("speech_recognition/"):
		name = name[len("speech_recognition/"):]
	for prefix, _ in DROPPED.items():
		if name == prefix or name.startswith(prefix.rstrip("/") + "/"):
			return True
	return False


def main():
	ap = argparse.ArgumentParser()
	ap.add_argument("--sdist", required=True, help="the SpeechRecognition %s sdist tarball" % UPSTREAM)
	ap.add_argument("--out", default=WHEELS, help="directory to write the wheel into (default: wheels/)")
	args = ap.parse_args()

	with open(args.sdist, "rb") as f:
		data = f.read()
	digest = hashlib.sha256(data).hexdigest()
	if SDIST_SHA256 != "PLACEHOLDER" and digest != SDIST_SHA256:
		sys.exit("the sdist is not the one this script was written for: sha256 %s" % digest)
	print("sdist sha256 %s" % digest)

	os.makedirs(args.out, exist_ok=True)
	out = os.path.join(args.out, WHEEL_NAME)

	# The sdist unpacks to speechrecognition-<version>/, and everything under it is relative to
	# the package root.
	entries = {}
	pkg_info = None
	with tarfile.open(args.sdist, "r:gz") as tf:
		for member in tf.getmembers():
			if not member.isfile():
				continue
			parts = member.name.split("/", 1)
			if len(parts) != 2:
				continue
			rel = parts[1]
			if rel == "PKG-INFO":
				pkg_info = tf.extractfile(member).read()
				continue
			# The sdist also carries the docs, the examples and a copy of the flac sources; a wheel
			# does not, and neither do we. Only the importable package and its licence go in.
			if not (rel.startswith("speech_recognition/") or rel in ("LICENSE.txt", "LICENSE")):
				continue
			if dropped(rel):
				continue
			entries[rel] = tf.extractfile(member).read()

	# PKG-INFO is the sdist's metadata; METADATA is the same thing with our version in it.
	if pkg_info is None:
		sys.exit("no PKG-INFO in the sdist, so the wheel would have no metadata")
	pkg = pkg_info.decode("utf-8")
	lines = []
	for line in pkg.splitlines():
		if line.startswith("Version: "):
			line = "Version: " + VERSION
		lines.append(line)
	metadata = "\n".join(lines) + "\n"
	# A post-release is not a different upstream release, and the metadata says so.
	metadata += ("Classifier: Development Status :: 5 - Production/Stable\n"
	             "Description-Content-Type: text/markdown\n")
	wheel = ("Wheel-Version: 1.0\n"
	         "Generator: tools/build_speechrecognition_wheel.py\n"
	         "Root-Is-Purelib: true\n"
	         "Tag: py3-none-any\n")

	written = []
	def add(zf, name, payload):
		zf.writestr(name, payload)
		written.append((name, payload))

	def record_line(name, payload):
		"""One RECORD row: path, sha256=<base64url without padding>, size in bytes.

		The hashes and sizes are not optional here. A row of "path,," is legal for pip, but
		Chaquopy reads the size back out of it and dies with
		"ValueError: invalid literal for int() with base 10: ''" before it packages anything.
		"""
		if isinstance(payload, str):
			payload = payload.encode("utf-8")
		digest = hashlib.sha256(payload).digest()
		encoded = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
		return "%s,sha256=%s,%d\n" % (name, encoded, len(payload))

	with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
		for rel in sorted(entries):
			add(zf, rel, entries[rel])
		add(zf, DIST_INFO + "/METADATA", metadata)
		add(zf, DIST_INFO + "/WHEEL", wheel)
		record = "".join(record_line(n, b) for n, b in written)
		record += "%s/RECORD,,\n" % DIST_INFO
		zf.writestr(DIST_INFO + "/RECORD", record)

	total = sum(os.path.getsize(os.path.join(args.out, WHEEL_NAME)) for _ in [0])
	print("wrote %s (%d bytes)" % (out, total))
	for prefix, why in DROPPED.items():
		print("  dropped %-20s %s" % (prefix, why))
	kept = sorted(entries)
	print("  kept %d files, the module among them: %s" % (len(kept), "speech_recognition/__init__.py" in kept))
	return 0


if __name__ == "__main__":
	sys.exit(main())
