"""Real pure-Python implementation of Python's audioop module (removed in Python 3.13)
so audio add-ons like Advanced Audio Themes perform real volume scaling, stereo/mono conversion,
resampling, and PCM math on Android. Part of Nvidiator Android. Covered by the GNU GPL version 2."""

import array
import math


class error(Exception):
	pass


def _typecode(width):
	if width == 1:
		return "b"
	if width == 2:
		return "h"
	if width == 4:
		return "i"
	raise error(f"Unsupported sample width: {width}")


def _limits(width):
	if width == 1:
		return -128, 127
	if width == 2:
		return -32768, 32767
	if width == 4:
		return -2147483648, 2147483647
	raise error(f"Unsupported sample width: {width}")


def _to_array(fragment, width):
	if len(fragment) % width != 0:
		fragment = fragment[: len(fragment) - (len(fragment) % width)]
	a = array.array(_typecode(width))
	a.frombytes(fragment)
	return a


def _clip(v, lo, hi):
	return hi if v >= hi else (lo if v <= lo else int(v))


def mul(fragment, width, factor):
	a = _to_array(fragment, width)
	lo, hi = _limits(width)
	f = float(factor)
	out = array.array(a.typecode, [_clip(x * f, lo, hi) for x in a])
	return out.tobytes()


def add(fragment1, fragment2, width):
	a1 = _to_array(fragment1, width)
	a2 = _to_array(fragment2, width)
	n = min(len(a1), len(a2))
	lo, hi = _limits(width)
	out = array.array(a1.typecode, [_clip(a1[i] + a2[i], lo, hi) for i in range(n)])
	return out.tobytes()


def bias(fragment, width, b):
	a = _to_array(fragment, width)
	lo, hi = _limits(width)
	b = int(b)
	out = array.array(a.typecode, [_clip(x + b, lo, hi) for x in a])
	return out.tobytes()


def tomono(fragment, width, lfactor, rfactor):
	a = _to_array(fragment, width)
	lo, hi = _limits(width)
	lf, rf = float(lfactor), float(rfactor)
	out = array.array(a.typecode, [
		_clip(a[i] * lf + a[i + 1] * rf, lo, hi)
		for i in range(0, len(a) - 1, 2)
	])
	return out.tobytes()


def tostereo(fragment, width, lfactor, rfactor):
	a = _to_array(fragment, width)
	lo, hi = _limits(width)
	lf, rf = float(lfactor), float(rfactor)
	out = array.array(a.typecode)
	for x in a:
		out.append(_clip(x * lf, lo, hi))
		out.append(_clip(x * rf, lo, hi))
	return out.tobytes()


def lin2lin(fragment, width, newwidth):
	if width == newwidth:
		return bytes(fragment)
	a = _to_array(fragment, width)
	shift = (newwidth - width) * 8
	tc = _typecode(newwidth)
	if shift > 0:
		out = array.array(tc, [x << shift for x in a])
	else:
		rshift = -shift
		out = array.array(tc, [x >> rshift for x in a])
	return out.tobytes()


def ratecv(fragment, width, nchannels, inrate, outrate, state, weightA=1, weightB=0):
	if inrate == outrate or not fragment:
		return bytes(fragment), state
	a = _to_array(fragment, width)
	ch = max(1, int(nchannels))
	frames = len(a) // ch
	if frames <= 0:
		return b"", state
	out_frames = max(1, round(frames * outrate / inrate))
	lo, hi = _limits(width)
	out = array.array(a.typecode, [0] * (out_frames * ch))
	step = inrate / outrate
	last = frames - 1
	for i in range(out_frames):
		pos = min(i * step, last)
		i0 = int(pos)
		frac = pos - i0
		i1 = min(i0 + 1, last)
		b0, b1, bo = i0 * ch, i1 * ch, i * ch
		for c in range(ch):
			s0, s1 = a[b0 + c], a[b1 + c]
			out[bo + c] = _clip(s0 + (s1 - s0) * frac, lo, hi)
	return out.tobytes(), state


def rms(fragment, width):
	a = _to_array(fragment, width)
	if not a:
		return 0
	return int(math.sqrt(sum(x * x for x in a) / len(a)))


def max(fragment, width):
	a = _to_array(fragment, width)
	if not a:
		return 0
	return __builtins__["max"](abs(x) for x in a)


def avg(fragment, width):
	a = _to_array(fragment, width)
	return int(sum(a) / len(a)) if a else 0


def minmax(fragment, width):
	a = _to_array(fragment, width)
	if not a:
		return (0, 0)
	return (__builtins__["min"](a), __builtins__["max"](a))


def reverse(fragment, width):
	a = _to_array(fragment, width)
	a.reverse()
	return a.tobytes()


def byteswap(fragment, width):
	a = _to_array(fragment, width)
	a.byteswap()
	return a.tobytes()
