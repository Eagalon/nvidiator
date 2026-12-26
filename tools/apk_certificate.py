#!/usr/bin/env python3
"""Prints the SHA-256 fingerprint of every signing certificate in an APK.

    python3 tools/apk_certificate.py path/to/app.apk

One line per certificate, uppercased and colon-separated the way `keytool -list` prints them, so a
fingerprint can be compared with the keystore it should have come from without either tool being
installed. It reads the v2/v3 APK Signing Block, which is what the builds here have: they carry no
META-INF/*.RSA at all, so a JAR-signature reader finds nothing and reports nothing.

It exits non-zero rather than printing nothing when it cannot find a certificate, because a caller
that reads silence as a pass is how a debug-signed build gets published as a release.

The format, for the next person: the signing block sits immediately before the ZIP central
directory and ends with the magic "APK Sig Block 42". It is a list of [8-byte length][4-byte id]
pairs. The v2 id is 0x7109871a and v3 is 0xf05368c0; in both, the pair's value starts with the
signers, a signer starts with its signed data, and the signed data's second length-prefixed field
is the certificate chain, first certificate first.
"""
import hashlib
import struct
import sys

MAGIC = b"APK Sig Block 42"
V2 = 0x7109871A
V3 = 0xF05368C0


class Cursor:
	def __init__(self, data, at=0):
		self.data = data
		self.at = at

	def uint32(self):
		if self.at + 4 > len(self.data):
			raise ValueError("ran off the end of the signing block")
		value = struct.unpack_from("<I", self.data, self.at)[0]
		self.at += 4
		return value

	def take(self, count):
		if self.at + count > len(self.data):
			raise ValueError("ran off the end of the signing block")
		value = self.data[self.at:self.at + count]
		self.at += count
		return value

	def block(self):
		"""A length-prefixed block: a uint32 length, then that many bytes."""
		return Cursor(self.take(self.uint32()))

	def done(self):
		return self.at >= len(self.data)


def signingBlock(apk):
	"""The APK Signing Block, or None when the APK has none."""
	with open(apk, "rb") as handle:
		data = handle.read()
	eocd = data.rfind(b"PK\x05\x06")
	if eocd < 0 or eocd + 22 > len(data):
		return None
	directory = struct.unpack_from("<I", data, eocd + 16)[0]
	if directory < 32 or data[directory - 16:directory] != MAGIC:
		return None
	size = struct.unpack_from("<Q", data, directory - 24)[0]
	start = directory - size - 8
	if start < 0:
		return None
	return data[start:directory]


def certificatesInBlock(block):
	"""The signing certificates the block carries, in its own order."""
	found = []
	pairs = Cursor(block, 8)
	# The block ends with a repeated size and the magic, neither of which is a pair.
	end = len(block) - 24
	while pairs.at < end:
		length = struct.unpack_from("<Q", block, pairs.at)[0]
		pairs.at += 8
		ident = pairs.uint32()
		value = pairs.take(length - 4)
		if ident not in (V2, V3):
			continue
		signers = Cursor(value).block()
		while not signers.done():
			signer = signers.block()
			signed = signer.block()
			signed.block()  # the digests
			chain = signed.block()
			while not chain.done():
				found.append(chain.block().data)
	return found


def fingerprint(der):
	return ":".join("%02X" % byte for byte in hashlib.sha256(der).digest())


def main(argv=None):
	argv = sys.argv[1:] if argv is None else argv
	if len(argv) != 1:
		print("usage: python3 tools/apk_certificate.py path/to/app.apk", file=sys.stderr)
		return 2
	apk = argv[0]
	block = signingBlock(apk)
	certs = certificatesInBlock(block) if block else []
	if not certs:
		print("No v2 or v3 signature found in %s." % apk, file=sys.stderr)
		return 1
	for der in certs:
		print(fingerprint(der))
	return 0


if __name__ == "__main__":
	sys.exit(main())
