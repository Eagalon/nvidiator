"""tools/apk_certificate.py reads the certificate out of a signed APK, and says so when it cannot.

Run with Python 3:  python3 tests/test_apk_certificate.py

The tool exists to answer one question with evidence - which key signed this build - because a
release signed with the wrong channel's key installs over the wrong app, and because a debug-signed
build has to be caught before it is published. It is the only reader of the v2/v3 APK Signing Block
here, so the offsets it uses are checked rather than trusted.

A synthetic APK is built the way the format says: the signing block sits immediately before the ZIP
central directory and ends with the magic, its pairs are length-prefixed, and the certificates are
the second field of the signer's signed data. The certificates here are not real X.509 blobs -
nothing in the tool parses one - so the check is that the exact bytes come back out and hash to the
expected fingerprint.
"""
import hashlib
import os
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
TOOL = os.path.join(ROOT, "tools", "apk_certificate.py")
MAGIC = b"APK Sig Block 42"
V2 = 0x7109871A

fails = 0


def check(label, got, want):
	global fails
	if got == want:
		print("PASS %s: %r" % (label, got))
	else:
		fails += 1
		print("FAIL %s: %r  wanted %r" % (label, got, want))


def checkTrue(label, value):
	check(label, bool(value), True)


def block(payload):
	"""A length-prefixed block, the way the signing block spells every one of its fields."""
	return struct.pack("<I", len(payload)) + payload


def fingerprint(certificate):
	return ":".join("%02X" % byte for byte in hashlib.sha256(certificate).digest())


def signedApk(path, certificates, ident=V2):
	"""Write an APK-shaped file whose signing block carries these certificates, in order."""
	chain = b"".join(block(certificate) for certificate in certificates)
	signed = block(b"") + block(chain)                    # digests, then the chain
	signer = block(signed) + block(b"") + block(b"")      # signed data, signatures, public key
	value = block(block(signer))                          # the signers
	pair = struct.pack("<Q", len(value) + 4) + struct.pack("<I", ident) + value
	size = struct.pack("<Q", len(pair) + 24)              # the block without its first field
	signing = size + pair + size + MAGIC
	central = b"PK\x01\x02" + b"\x00" * 44
	# End of central directory: the size of the directory at offset 12 and its offset at 16, which
	# is the field that leads to the signing block.
	eocd = (b"PK\x05\x06" + b"\x00" * 8 + struct.pack("<I", len(central))
		+ struct.pack("<I", len(signing)) + b"\x00\x00")
	with open(path, "wb") as handle:
		handle.write(signing + central + eocd)


def run(path):
	return subprocess.run([sys.executable, TOOL, path], capture_output=True, text=True)


work = tempfile.mkdtemp()
first, second = bytes(range(64)), bytes(range(64, 128))

one = os.path.join(work, "signed.apk")
signedApk(one, [first])
result = run(one)
check("a signed APK is read", result.returncode, 0)
check("and prints its certificate's fingerprint", result.stdout.strip(), fingerprint(first))

chain = os.path.join(work, "chain.apk")
signedApk(chain, [first, second])
result = run(chain)
check("a chain prints one line per certificate", len(result.stdout.strip().splitlines()), 2)
check("first certificate first", result.stdout.strip().splitlines()[0], fingerprint(first))
check("and the second after it", result.stdout.strip().splitlines()[1], fingerprint(second))

# A file that is not a signed APK must fail rather than print nothing: a caller that reads silence
# as a pass is how a debug-signed build gets published as a release.
plain = os.path.join(work, "plain.apk")
with open(plain, "wb") as handle:
	handle.write(b"PK\x05\x06" + b"\x00" * 18)
result = run(plain)
check("an APK with no signature block fails", result.returncode, 1)
checkTrue("and says why", "No v2 or v3 signature" in result.stderr)

unknown = os.path.join(work, "unknown.apk")
signedApk(unknown, [first], ident=0x42726577)
check("a signature scheme it cannot read fails", run(unknown).returncode, 1)

check("no argument is a usage error", subprocess.run([sys.executable, TOOL],
	capture_output=True, text=True).returncode, 2)

print()
print("%d failed" % fails)
sys.exit(1 if fails else 0)
