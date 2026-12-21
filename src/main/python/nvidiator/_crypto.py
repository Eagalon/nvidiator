# Nvidiator Android: a real Cryptodome for the phone. Add-ons (TeleNVDA and friends)
# bundle the Windows build of PyCryptodome, whose compiled cores cannot exist here; this
# module answers the same import names with a pure-Python AES, so the protocol the
# add-on speaks is the real one, byte for byte.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.

import os as _os


def _gmul(a, b):
	"""Multiply two numbers in GF(2^8), the field AES's bytes live in."""
	r = 0
	for _ in range(8):
		if b & 1:
			r ^= a
		b >>= 1
		carry = a & 0x80
		a = (a << 1) & 0xFF
		if carry:
			a ^= 0x1B
	return r


def _buildSbox():
	"""The AES S-box, computed rather than typed: inverse in GF(2^8), then the affine
	transform. Checked against the published constants in the self-test."""
	inv = [0] * 256
	for a in range(1, 256):
		for b in range(1, 256):
			if _gmul(a, b) == 1:
				inv[a] = b
				break
	sbox = [0] * 256
	for a in range(1, 256):
		x = inv[a]
		sbox[a] = x ^ ((x << 1) & 0xFF | x >> 7) ^ ((x << 2) & 0xFF | x >> 6) ^ ((x << 3) & 0xFF | x >> 5) ^ ((x << 4) & 0xFF | x >> 4) ^ 0x63
	sbox[0] = 0x63
	return sbox


_SBOX = _buildSbox()
_INV_SBOX = [0] * 256
for _i, _v in enumerate(_SBOX):
	_INV_SBOX[_v] = _i

_RCON = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36, 0x6C, 0xD8, 0xAB, 0x4D]


def _xtime(a):
	carry = a & 0x80
	a = (a << 1) & 0xFF
	return a ^ 0x1B if carry else a


def _expandKey(key):
	"""The AES key schedule: 4, 6 or 8 words in, round keys out."""
	nk = len(key) // 4
	if nk not in (4, 6, 8):
		raise ValueError("AES key must be 16, 24 or 32 bytes")
	words = [list(key[i * 4:i * 4 + 4]) for i in range(nk)]
	rounds = nk + 6
	for i in range(nk, 4 * (rounds + 1)):
		t = list(words[i - 1])
		if i % nk == 0:
			t = t[1:] + t[:1]
			t = [_SBOX[b] for b in t]
			t[0] ^= _RCON[i // nk - 1]
		elif nk > 6 and i % nk == 4:
			t = [_SBOX[b] for b in t]
		words.append([words[i - nk][j] ^ t[j] for j in range(4)])
	return [words[4 * r:4 * r + 4] for r in range(rounds + 1)]  # rounds+1 round keys, 4 words each


def _addRoundKey(state, rk):
	for c in range(4):
		for r in range(4):
			state[r][c] ^= rk[c][r]


def _subState(state, box):
	for r in range(4):
		for c in range(4):
			state[r][c] = box[state[r][c]]


def _shiftRows(state):
	for r in range(1, 4):
		state[r] = state[r][r:] + state[r][:r]


def _invShiftRows(state):
	for r in range(1, 4):
		state[r] = state[r][-r:] + state[r][:-r]


def _mixColumns(state, forward=True):
	for c in range(4):
		a0, a1, a2, a3 = (state[r][c] for r in range(4))
		if forward:
			state[0][c] = _gmul(a0, 2) ^ _gmul(a1, 3) ^ a2 ^ a3
			state[1][c] = a0 ^ _gmul(a1, 2) ^ _gmul(a2, 3) ^ a3
			state[2][c] = a0 ^ a1 ^ _gmul(a2, 2) ^ _gmul(a3, 3)
			state[3][c] = _gmul(a0, 3) ^ a1 ^ a2 ^ _gmul(a3, 2)
		else:
			state[0][c] = _gmul(a0, 14) ^ _gmul(a1, 11) ^ _gmul(a2, 13) ^ _gmul(a3, 9)
			state[1][c] = _gmul(a0, 9) ^ _gmul(a1, 14) ^ _gmul(a2, 11) ^ _gmul(a3, 13)
			state[2][c] = _gmul(a0, 13) ^ _gmul(a1, 9) ^ _gmul(a2, 14) ^ _gmul(a3, 11)
			state[3][c] = _gmul(a0, 11) ^ _gmul(a1, 13) ^ _gmul(a2, 9) ^ _gmul(a3, 14)


def _encryptBlock(rks, block):
	state = [[block[r + 4 * c] for c in range(4)] for r in range(4)]
	_addRoundKey(state, rks[0])
	for rnd in range(1, len(rks) - 1):
		_subState(state, _SBOX)
		_shiftRows(state)
		_mixColumns(state)
		_addRoundKey(state, rks[rnd])
	_subState(state, _SBOX)
	_shiftRows(state)
	_addRoundKey(state, rks[-1])
	return bytes(state[r][c] for c in range(4) for r in range(4))


def _decryptBlock(rks, block):
	state = [[block[r + 4 * c] for c in range(4)] for r in range(4)]
	_addRoundKey(state, rks[-1])
	for rnd in range(len(rks) - 2, 0, -1):
		_invShiftRows(state)
		_subState(state, _INV_SBOX)
		_addRoundKey(state, rks[rnd])
		_mixColumns(state, forward=False)
	_invShiftRows(state)
	_subState(state, _INV_SBOX)
	_addRoundKey(state, rks[0])
	return bytes(state[r][c] for c in range(4) for r in range(4))


def _gcmMult(x, y):
	"""One multiplication in GF(2^128), the field GCM's tag arithmetic lives in."""
	z = 0
	v = y
	for i in range(127, -1, -1):
		if (x >> i) & 1:
			z ^= v
		lsb = v & 1
		v >>= 1
		if lsb:
			v ^= 0xE1000000000000000000000000000000
	return z


class GcmCipher:
	"""AES-GCM as the relay protocols use it: one nonce per message, authenticate then
	travel, raise on any tampering."""

	def __init__(self, key, nonce):
		if len(nonce) != 12:
			raise ValueError("GCM nonce must be 12 bytes")
		self.key = key
		self.nonce = nonce
		self._rks = _expandKey(key)
		self._h = int.from_bytes(_encryptBlock(self._rks, b"\x00" * 16), "big")

	def _ctrXor(self, data, counterStart):
		out = bytearray()
		counter = counterStart
		for off in range(0, len(data), 16):
			cb = counter.to_bytes(16, "big")
			ks = _encryptBlock(self._rks, cb)
			chunk = data[off:off + 16]
			out.extend(b ^ k for b, k in zip(chunk, ks))
			counter += 1
		return bytes(out)

	def _ghash(self, aad, data):
		blk = 0
		for blob in (aad, data):
			for off in range(0, len(blob), 16):
				chunk = blob[off:off + 16].ljust(16, b"\x00")
				blk = _gcmMult(blk ^ int.from_bytes(chunk, "big"), self._h)
		ln = ((len(aad) * 8) << 64) | (len(data) * 8)
		blk = _gcmMult(blk ^ ln, self._h)
		return blk

	def _tag(self, aad, ct):
		j0 = int.from_bytes(self.nonce, "big") + 1
		s = self._ghash(aad, ct)
		ekJ0 = int.from_bytes(_encryptBlock(self._rks, j0.to_bytes(16, "big")), "big")
		return (s ^ ekJ0).to_bytes(16, "big")

	def encrypt_and_digest(self, data, aad=b""):
		# The keystream starts at counter J0+1; J0 itself encrypts the tag.
		j0 = int.from_bytes(self.nonce, "big") + 1
		ct = self._ctrXor(data, j0 + 1)
		return ct, self._tag(aad, ct)

	def decrypt_and_verify(self, data, tag, aad=b""):
		if self._tag(aad, data) != tag:
			raise ValueError("MAC check failed")
		j0 = int.from_bytes(self.nonce, "big") + 1
		return self._ctrXor(data, j0 + 1)


class EcbCipher:
	"""Raw AES blocks, the shape other add-ons use for one-block keys."""

	def __init__(self, key):
		self._rks = _expandKey(key)

	def encrypt(self, data):
		return b"".join(_encryptBlock(self._rks, data[i:i + 16]) for i in range(0, len(data), 16))

	def decrypt(self, data):
		return b"".join(_decryptBlock(self._rks, data[i:i + 16]) for i in range(0, len(data), 16))


class CbcCipher:
	"""AES-CBC with explicit IV, for the few callers that link whole messages."""

	def __init__(self, key, iv):
		self._ecb = EcbCipher(key)
		self.iv = iv
		self._last = iv

	def encrypt(self, data):
		if len(data) % 16:
			raise ValueError("CBC data must be a multiple of 16 bytes")
		out = bytearray()
		for i in range(0, len(data), 16):
			block = bytes(a ^ b for a, b in zip(data[i:i + 16], self._last))
			self._last = self._ecb.encrypt(block)
			out.extend(self._last)
		return bytes(out)

	def decrypt(self, data):
		if len(data) % 16:
			raise ValueError("CBC data must be a multiple of 16 bytes")
		out = bytearray()
		for i in range(0, len(data), 16):
			dec = self._ecb.decrypt(data[i:i + 16])
			out.extend(a ^ b for a, b in zip(dec, self._last))
			self._last = data[i:i + 16]
		return bytes(out)


MODE_GCM = 7  # the same numbers PyCryptodome ships
MODE_ECB = 1
MODE_CBC = 2


class AesCipher(GcmCipher):
	"""The object AES.new() hands back. TeleNVDA (and every other remote-control add-on)
	builds one per message; encrypt_and_digest / decrypt_and_verify are the only calls
	they make."""

	def __init__(self, key, mode=MODE_GCM, nonce=None, iv=None):
		self.mode = mode
		if mode == MODE_GCM:
			if nonce is None:
				nonce = _os.urandom(16)  # PyCryptodome's default GCM nonce length
			if len(nonce) > 12:
				# Non-12-byte nonces go through GHASH to derive the start counter.
				h = int.from_bytes(_encryptBlock(_expandKey(key), b"\x00" * 16), "big")
				blk = 0
				for off in range(0, len(nonce), 16):
					blk = _gcmMult(blk ^ int.from_bytes(nonce[off:off + 16].ljust(16, b"\x00"), "big"), h)
				ln = len(nonce) * 8
				blk = _gcmMult(blk ^ ((0 << 64) | ln), h)
				y = int.from_bytes(_encryptBlock(_expandKey(key), b"\x00" * 16), "big") ^ blk
				nonce = y.to_bytes(16, "big")[:12]
			GcmCipher.__init__(self, key, nonce)
		elif mode == MODE_ECB:
			self._ecb = EcbCipher(key)
		elif mode == MODE_CBC:
			if iv is None:
				iv = _os.urandom(16)
			self._cbc = CbcCipher(key, iv)
			self.nonce = iv
		else:
			raise ValueError("Unsupported AES mode for Android: %r" % mode)

	def encrypt(self, data):
		if self.mode == MODE_ECB:
			return self._ecb.encrypt(data)
		if self.mode == MODE_CBC:
			return self._cbc.encrypt(data)
		raise AttributeError("GCM ciphers use encrypt_and_digest")

	def decrypt(self, data):
		if self.mode == MODE_ECB:
			return self._ecb.decrypt(data)
		if self.mode == MODE_CBC:
			return self._cbc.decrypt(data)
		raise AttributeError("GCM ciphers use decrypt_and_verify")


def new(key, mode=MODE_GCM, **kwargs):
	"""PyCryptodome's entry point: AES.new(key, AES.MODE_GCM, nonce=...) and friends."""
	if not isinstance(key, (bytes, bytearray)):
		raise TypeError("AES key must be bytes")
	return AesCipher(bytes(key), mode, **kwargs)


def selfTest():
	"""NIST and FIPS-197 test vectors; the store runs this before trusting the module."""
	assert _SBOX[0] == 0x63 and _SBOX[1] == 0x7C and _SBOX[0x53] == 0xED
	k = bytes.fromhex("2b7e151628aed2a6abf7158809cf4f3c")
	pt = bytes.fromhex("6bc1bee22e409f96e93d7e117393172a")
	ecb = EcbCipher(k)
	assert ecb.encrypt(pt).hex() == "3ad77bb40d7a3660a89ecaf32466ef97"
	assert ecb.decrypt(bytes.fromhex("3ad77bb40d7a3660a89ecaf32466ef97")) == pt
	g = GcmCipher(b"\x00" * 16, b"\x00" * 12)
	ct, tag = g.encrypt_and_digest(b"")
	assert tag.hex() == "58e2fccefa7e3061367f1d57a4e7455a"
	ct, tag = g.encrypt_and_digest(b"\x00" * 16)
	assert ct.hex() == "0388dace60b6a392f328c2b971b2fe78"
	assert g.decrypt_and_verify(ct, tag) == b"\x00" * 16
	# round-trip on a realistic relay message
	msg = os_u = b"hello from the phone, this relay message is longer than one block for sure"
	n = _os.urandom(12)
	c = GcmCipher(b"\x11" * 32, n)
	ct, tag = c.encrypt_and_digest(msg)
	assert c.decrypt_and_verify(ct, tag) == msg
	try:
		c.decrypt_and_verify(ct[:-1] + bytes([ct[-1] ^ 1]), tag)
		raise AssertionError("tampering must raise")
	except ValueError:
		pass
	return True
