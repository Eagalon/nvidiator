"""A real stand-in for steam_audio.dll, the Windows library the Advanced Audio Themes add-on
uses to place a sound in 3D (process_sound) and to add room echo (apply_reverb).

On Android there is no such DLL. This does the same job in plain Python:
- left and right level from the horizontal angle (equal-power pan, centre stays as loud as before)
- the far ear hears the sound a little later (up to about 0.66 ms) and a little duller
- sounds above are a little softer, sounds below are duller
- reverb: four echo loops and a stereo spread, mixed with the dry sound
The add-on's own pitch and volume changes happen before this, in the add-on.
The output is 16-bit stereo, the same as the DLL gives.
"""
import array
import ctypes
import math
import threading

_bufs = {}
_lock = threading.Lock()
_state = {
	"rate": 44100, "frame": 1024, "room": 0.5, "damp": 0.5, "wet": 0.33, "dry": 0.7, "width": 1.0, "init": False,
}
lastCall = {}


def _v(x):
	return float(getattr(x, "value", x))


def _clip16(vals):
	return array.array("h", [32767 if v >= 32767 else (-32768 if v <= -32768 else int(v)) for v in vals])


def position(samples, angleX, angleY, rate=44100):
	"""Mono floats (-1..1) to two lists of floats (left, right) placed at the angles."""
	az = max(-90.0, min(90.0, float(angleX)))
	el = max(-90.0, min(90.0, float(angleY)))
	s = math.sin(math.radians(az))
	pan = (az / 90.0 + 1.0) / 2.0 * (math.pi / 2.0)
	gl = math.cos(pan) * math.sqrt(2.0)
	gr = math.sin(pan) * math.sqrt(2.0)
	elev = 1.0 - 0.25 * abs(el) / 90.0
	x = [float(v) for v in samples]
	# duller copy: a two-point average (cheap low-pass)
	dull = [x[0]] + [(a + b) * 0.5 for a, b in zip(x[1:], x)] if x else []
	farMix = min(1.0, abs(s) * 0.8)
	below = min(1.0, max(0.0, -el / 90.0) * 0.6)

	def blend(src, amount):
		if amount <= 0.001 or not src:
			return src
		k = 1.0 - amount
		return [a * k + d * amount for a, d in zip(src, dull)]

	leftSrc = blend(x, below + (farMix if az > 0 else 0.0))
	rightSrc = blend(x, below + (farMix if az < 0 else 0.0))
	d = int(round(0.00066 * rate * abs(s)))
	left = [v * gl * elev for v in leftSrc]
	right = [v * gr * elev for v in rightSrc]
	if d:
		if az > 0:  # sound on the right: left ear is the far one
			left = [0.0] * d + left
			right = right + [0.0] * d
		else:
			right = [0.0] * d + right
			left = left + [0.0] * d
	return left, right


def _interleave(left, right):
	n = min(len(left), len(right))
	out = array.array("h", bytes(n * 4))
	out[0::2] = _clip16([v * 32767.0 for v in left[:n]])
	out[1::2] = _clip16([v * 32767.0 for v in right[:n]])
	return out.tobytes()


def _comb(x, delay, g):
	y = list(x)
	n = len(x)
	for start in range(delay, n, delay):
		end = min(start + delay, n)
		y[start:end] = [b + g * p for b, p in zip(x[start:end], y[start - delay:end - delay])]
	return y


def reverb(stereo16, rate=44100):
	"""Interleaved 16-bit stereo bytes in, the same with room echo added out (longer by the tail)."""
	a = array.array("h")
	a.frombytes(stereo16[:len(stereo16) - (len(stereo16) % 4)])
	L = [v / 32768.0 for v in a[0::2]]
	R = [v / 32768.0 for v in a[1::2]]
	room, damp, wet, dry, width = _state["room"], _state["damp"], _state["wet"], _state["dry"], _state["width"]
	tail = int(rate * min(1.0, 0.15 + 0.85 * room))
	L = L + [0.0] * tail
	R = R + [0.0] * tail
	mono = [(l + r) * 0.5 for l, r in zip(L, R)]
	g = min(0.92, 0.55 + 0.4 * room) * (1.0 - 0.25 * damp)
	scale = rate / 44100.0
	wetA = None
	wetB = None
	for dA, dB in ((1116, 1139), (1188, 1211), (1277, 1300), (1356, 1379)):
		cA = _comb(mono, max(1, int(dA * scale)), g)
		cB = _comb(mono, max(1, int(dB * scale)), g)
		wetA = cA if wetA is None else [p + q for p, q in zip(wetA, cA)]
		wetB = cB if wetB is None else [p + q for p, q in zip(wetB, cB)]
	w1 = (1.0 + width) / 2.0
	w2 = (1.0 - width) / 2.0
	k = wet * 0.25 * 0.5
	outL = [dry * l + k * (p * w1 + q * w2) for l, p, q in zip(L, wetA, wetB)]
	outR = [dry * r + k * (q * w1 + p * w2) for r, p, q in zip(R, wetA, wetB)]
	return _interleave(outL, outR)


class FakeSteamAudio:
	"""What ctypes.CDLL('steam_audio.dll') gives back."""

	def __init__(self, name="steam_audio.dll"):
		self._name = name

		def initialize_steam_audio(rate, frame):
			_state["rate"] = int(_v(rate))
			_state["frame"] = int(_v(frame))
			_state["init"] = True
			return True

		def cleanup_steam_audio():
			_state["init"] = False

		def set_reverb_settings(room, damp, wet, dry, width):
			_state.update(room=max(0.0, min(1.0, _v(room))), damp=max(0.0, min(1.0, _v(damp))),
				wet=max(0.0, min(1.0, _v(wet))), dry=max(0.0, min(1.0, _v(dry))), width=max(0.0, min(1.0, _v(width))))
			return True

		def _give(data, outPtr, outLen):
			buf = ctypes.create_string_buffer(bytes(data), max(len(data), 1))
			addr = ctypes.addressof(buf)
			with _lock:
				_bufs[addr] = buf
			ptr = getattr(outPtr, "_obj", outPtr)
			ctypes.memmove(ctypes.addressof(ptr), ctypes.byref(ctypes.c_void_p(addr)), ctypes.sizeof(ctypes.c_void_p))
			len_ = getattr(outLen, "_obj", outLen)
			len_.value = len(data) // 2

		def process_sound(inPtr, inLen, ax, ay, outPtr, outLen):
			n = int(_v(inLen))
			if isinstance(inPtr, (bytes, bytearray)):
				raw = bytes(inPtr)[:n * 4]
			else:
				addr = ctypes.cast(inPtr, ctypes.c_void_p).value
				raw = ctypes.string_at(addr, n * 4) if n > 0 and addr else b""
			f = array.array("f")
			f.frombytes(raw)
			left, right = position(f, _v(ax), _v(ay), _state["rate"])
			data = _interleave(left, right)
			lastCall.update(kind="process", angleX=_v(ax), angleY=_v(ay), inSamples=n, outBytes=len(data))
			_give(data, outPtr, outLen)
			return True

		def apply_reverb(inPtr, inLen, outPtr, outLen):
			n = int(_v(inLen))
			if isinstance(inPtr, (bytes, bytearray)):
				raw = bytes(inPtr)[:n * 2]
			else:
				addr = ctypes.cast(inPtr, ctypes.c_void_p).value
				raw = ctypes.string_at(addr, n * 2) if n > 0 and addr else b""
			data = reverb(raw, _state["rate"])
			lastCall.update(kind="reverb", inBytes=len(raw), outBytes=len(data))
			_give(data, outPtr, outLen)
			return True

		def free_output_sound(ptr):
			try:
				addr = ctypes.cast(ptr, ctypes.c_void_p).value
			except Exception:
				return
			with _lock:
				_bufs.pop(addr, None)

		self.initialize_steam_audio = initialize_steam_audio
		self.cleanup_steam_audio = cleanup_steam_audio
		self.set_reverb_settings = set_reverb_settings
		self.process_sound = process_sound
		self.apply_reverb = apply_reverb
		self.free_output_sound = free_output_sound


def isSteamAudio(name):
	base = str(name).replace("\\", "/").split("/")[-1].lower()
	return "steam_audio" in base or base in ("phonon.dll", "libphonon.so")
