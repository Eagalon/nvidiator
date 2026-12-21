"""A stand-in for the BASS audio library (bass.dll) so add-ons that ship it for Windows,
such as Weather Plus, load and play their sounds on Android.

Only the small part add-ons really use is real: opening a sound file, setting its volume and
playing it. Every other BASS call answers "done" and does nothing.
"""
import ctypes
import threading

_streams = {}
_next = [0x1000]
_lock = threading.Lock()

BASS_ATTRIB_VOL = 2


def _text(v):
    if isinstance(v, (bytes, bytearray)):
        return bytes(v).decode("utf-8", "replace")
    return str(v)


def _play(handle):
    st = _streams.get(handle)
    if not st or not st.get("path"):
        return
    vol = st.get("vol", 1.0)
    try:
        from nvidiator import androidApi
        pct = max(0, min(100, int(round(vol * 100))))
        androidApi.playFileStereo(st["path"], pct, pct)
    except Exception:
        pass


def _call(name, args):
    if name == "BASS_StreamCreateFile":
        # (mem, file, offset, length, flags)
        with _lock:
            _next[0] += 1
            h = _next[0]
            _streams[h] = {"path": _text(args[1]) if len(args) > 1 else "", "vol": 1.0}
        return h
    if name == "BASS_ChannelSetAttribute":
        h, attrib, value = args[0], args[1], args[2]
        if h in _streams and attrib == BASS_ATTRIB_VOL:
            _streams[h]["vol"] = float(getattr(value, "value", value))
        return 1
    if name == "BASS_ChannelPlay":
        h = args[0]
        # The add-on sets the volume right after Play, so start a moment later.
        t = threading.Timer(0.05, _play, (h,))
        t.daemon = True
        t.start()
        return 1
    if name in ("BASS_StreamFree", "BASS_ChannelStop"):
        _streams.pop(args[0] if args else None, None)
        return 1
    return 1


class FakeBass:
    """What ctypes.WinDLL('bass.dll') gives back."""

    def __init__(self, name):
        self._name = name

    def __getitem__(self, name):
        return lambda *a: _call(name, a)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a: _call(name, a)


def winFuncType(restype, *argtypes, **kw):
    """ctypes.WINFUNCTYPE: a real prototype, except that binding it to the BASS stand-in
    (`proto(("BASS_Init", bass_module))`) gives a plain Python function."""
    real = ctypes.CFUNCTYPE(restype, *argtypes, **kw)

    class Proto(real):
        _flags_ = real._flags_
        _argtypes_ = real._argtypes_
        _restype_ = real._restype_

        def __new__(cls, *a, **k):
            if len(a) == 1 and isinstance(a[0], tuple) and len(a[0]) >= 2 and isinstance(a[0][1], FakeBass):
                name = a[0][0]
                return lambda *args: _call(name, args)
            return real.__new__(cls, *a, **k)

        def __init__(self, *a, **k):
            pass

    Proto.__name__ = "WINFUNCTYPE"
    return Proto
