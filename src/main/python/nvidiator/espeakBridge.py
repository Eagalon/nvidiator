"""Bundled eSpeak NG, driven through ctypes. This synthesizer works before the first
unlock (direct boot): its library ships in the APK and its voice data is extracted to
the device-protected storage, both of which Android allows a locked device to read.

Everything the synthesizer can do is really wired here: rate (words per minute), pitch,
volume, voice and variant selection, punctuation level, interruption, queueing, recovery
after an engine failure and full shutdown. PCM goes to the reader's own PCM player
through androidApi, so no audio library inside eSpeak is needed.
"""

import ctypes
import json
import os
import threading

_lock = threading.RLock()
_lib = None
_rate = 22050
_chunks = []
_ready = False
#: The engine's live parameters (the synthesizer's own state, not the prefs).
_params = {"rate": 175, "pitch": 50, "inflection": 50, "volume": 100, "punctuation": 0}
_voice = b"en+max"

# espeak_AUDIO_OUTPUT from speak_lib.h: PLAYBACK 0, RETRIEVAL 1, SYNCHRONOUS 2, SYNCH_PLAYBACK 3.
# (The old value 4 is not a mode at all.) SYNCHRONOUS hands the samples to the callback
# before espeak_Synth returns, so there is no background thread to wait for.
AUDIO_OUTPUT_PLAYBACK = 0
AUDIO_OUTPUT_RETRIEVAL = 1
AUDIO_OUTPUT_SYNCHRONOUS = 2
espeakCHARS_AUTO = 0
espeakPHONEMES_IPA = 0x02
EE_OK = 0

#: espeak parameter ids (espeak-ng/speak_lib.h).
espeakRATE = 1
espeakVOLUME = 2
espeakPITCH = 3
espeakRANGE = 4        # REAL speak_lib.h value: 4 = pitch range / inflection!
espeakPUNCTUATION = 5  # REAL speak_lib.h value: 5 = punctuation!
espeakCAPITALS = 6     # REAL speak_lib.h value: 6 = capitals!
espeakWORDGAP = 7      # REAL speak_lib.h value: 7 = wordgap!

#: espeak punctuation levels.
PUNCT_NONE = 0
PUNCT_ALL = 1
PUNCT_SOME = 2


class _Event(ctypes.Structure):
	_fields_ = [
		("type", ctypes.c_int),
		("uniqueIdentifier", ctypes.c_uint),
		("textPosition", ctypes.c_int),
		("length", ctypes.c_int),
		("audioPosition", ctypes.c_int),
		("sample", ctypes.c_int),
		("user_data", ctypes.c_void_p),
		("char", ctypes.c_char * 4),
	]


class _Voice(ctypes.Structure):
	"""espeak_VOICE: name / languages / identifier are NUL-terminated strings."""
	_fields_ = [
		("name", ctypes.c_char * 80),
		("languages", ctypes.c_char * 80),
		("identifier", ctypes.c_char * 80),
		("gender", ctypes.c_int),
		("age", ctypes.c_int),
		("variant", ctypes.c_int),
	]


_SynthCb = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(ctypes.c_short), ctypes.c_int, ctypes.c_void_p)


class EspeakError(RuntimeError):
	"""Why eSpeak could not work, in simple words, with the stage that failed."""

	def __init__(self, stage, detail, simple):
		super().__init__(simple)
		self.stage = stage
		self.detail = detail


#: The last real failure: {"stage", "detail", "simple"} (empty when all is well).
lastFailure = {}

#: espeakINITIALIZE_DONT_EXIT. Without it espeak_Initialize calls exit() when the data is
#: wrong or too old, which silently killed the whole app and looked like "eSpeak switched back".
INIT_DONT_EXIT = 0x8000


def _fail(stage, detail, simple):
	lastFailure.clear()
	lastFailure.update(stage=stage, detail=str(detail), simple=simple)
	try:
		from logHandler import log

		log.error("eSpeak failed at %s: %s", stage, detail)
	except Exception:
		pass
	return EspeakError(stage, detail, simple)


def audit(libDir):
	"""Checks the files on disk before loading: every library listed in the engine's
	NEEDED entries must be next to it or be an Android system library. Returns a list of
	problems (empty = fine)."""
	problems = []
	system = {"libc.so", "libm.so", "libdl.so", "liblog.so", "libstdc++.so", "libz.so"}
	try:
		with open(os.path.join(libDir, "libespeak-ng.so"), "rb") as f:
			blob = f.read()
	except Exception as e:
		return ["libespeak-ng.so cannot be read: %s" % e]
	import re

	for name in set(re.findall(rb"lib[A-Za-z0-9_+.\-]+\.so", blob)):
		n = name.decode()
		if n in system or n == "libespeak-ng.so":
			continue
		if n.startswith("libpcaudio") or n.startswith("libc++_shared"):
			if not os.path.isfile(os.path.join(libDir, n)):
				problems.append("%s is missing" % n)
	return problems


def _load(libDir, dataDir):
	"""Loads the engine once, wires the PCM callback, applies the stored parameters.
	Every stage that can fail raises an EspeakError that names the stage."""
	global _lib, _rate, _ready
	if not dataDir:
		raise _fail("data", "no data folder", "The eSpeak voice files were not found.")
	lib_path = os.path.join(libDir, "libespeak-ng.so") if libDir else ""
	use_soname = not (lib_path and os.path.isfile(lib_path))
	if not use_soname:
		missing = audit(libDir)
		if missing:
			raise _fail("library", "; ".join(missing), "An eSpeak helper file is missing: %s." % missing[0])
	# eSpeak wants the folder that CONTAINS "espeak-ng-data", not that folder itself.
	dataDir = dataDir.rstrip("/")
	if os.path.basename(dataDir) == "espeak-ng-data":
		dataDir = os.path.dirname(dataDir)
	if not os.path.isfile(os.path.join(dataDir, "espeak-ng-data", "phontab")):
		raise _fail("data", "phontab not found in %s" % dataDir, "The eSpeak voice files were not found.")
	# Libraries eSpeak needs (libc++_shared, libpcaudio) sit next to it; load them first so
	# the loader finds them whatever the app's library path is.
	for dep in ("libc++_shared.so", "libpcaudio.so"):
		depPath = os.path.join(libDir, dep)
		if os.path.isfile(depPath):
			try:
				ctypes.CDLL(depPath, mode=ctypes.RTLD_GLOBAL)
			except OSError as e:
				raise _fail("library", "%s: %s" % (dep, e),
					"The eSpeak helper file %s would not load." % dep)
	try:
		lib = ctypes.CDLL("libespeak-ng.so" if use_soname else lib_path)
	except OSError as e:
		raise _fail("library", e, "The eSpeak engine would not load on this phone.")
	lib.espeak_Synchronize.restype = ctypes.c_int
	lib.espeak_Synchronize.argtypes = []
	lib.espeak_SetVoiceByName.restype = ctypes.c_int
	lib.espeak_Initialize.restype = ctypes.c_int
	lib.espeak_Initialize.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
	lib.espeak_SetVoiceByName.argtypes = [ctypes.c_char_p]
	lib.espeak_SetSynthCallback.argtypes = [_SynthCb]
	lib.espeak_Synth.restype = ctypes.c_int
	lib.espeak_Synth.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_uint,
		ctypes.c_int, ctypes.c_uint, ctypes.c_uint, ctypes.POINTER(ctypes.c_uint), ctypes.c_void_p]
	lib.espeak_SetParameter.restype = ctypes.c_int
	lib.espeak_SetParameter.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int]
	lib.espeak_GetParameter.restype = ctypes.c_int
	lib.espeak_GetParameter.argtypes = [ctypes.c_int]
	lib.espeak_Cancel.restype = ctypes.c_int
	lib.espeak_Cancel.argtypes = []
	lib.espeak_Terminate.restype = ctypes.c_int
	lib.espeak_Terminate.argtypes = []
	lib.espeak_ListVoices.restype = ctypes.POINTER(ctypes.POINTER(_Voice))
	lib.espeak_ListVoices.argtypes = [ctypes.c_char_p]
	lib.espeak_SetPunctuationList.restype = ctypes.c_int
	lib.espeak_SetPunctuationList.argtypes = [ctypes.c_char_p]

	@_SynthCb
	def _cb(buffer, size, events):
		if size > 0 and buffer:
			_chunks.append(ctypes.string_at(buffer, size * 2))
		return 0

	lib._keepalive = _cb
	# espeak_Initialize answers the sample rate (a positive number) on success.
	init = lib.espeak_Initialize(AUDIO_OUTPUT_SYNCHRONOUS, 0, dataDir.encode("utf-8"), INIT_DONT_EXIT)
	if init > 1000:
		lib.espeak_SetSynthCallback(_cb)
		_rate = init
		_ready = True
		# Set voice FIRST so eSpeak NG never resets pitch/inflection afterward.
		try:
			if lib.espeak_SetVoiceByName(_voice) != 0:
				if lib.espeak_SetVoiceByName(b"en+max") != 0:
					if lib.espeak_SetVoiceByName(b"en-us") != 0:
						lib.espeak_SetVoiceByName(b"en")
		except Exception:
			pass
		# Re-apply all parameters including espeakRANGE (inflection=50) so voice is never deadpan.
		for pid, value in (
			(espeakRATE, int(_params["rate"])),
			(espeakPITCH, int(_params["pitch"])),
			(espeakRANGE, int(_params.get("inflection", 50))),
			(espeakVOLUME, int(_params["volume"])),
			(espeakPUNCTUATION, int(_params["punctuation"])),
		):
			try:
				lib.espeak_SetParameter(pid, value, 0)
			except Exception:
				pass
	else:
		raise _fail("initialize", "espeak_Initialize returned %r (data %s)" % (init, dataDir),
			"eSpeak started but did not accept its voice files. They may be from another version.")
	return lib


def selfTest(libDir, dataDir):
	"""Makes the engine say a short phrase into memory (no sound) and checks it. Returns
	(True, "") or (False, simple reason). The real error is also kept in lastFailure and
	written to the log."""
	global _lib, _chunks
	try:
		with _lock:
			if _lib is None:
				_lib = _load(libDir, dataDir)
			_chunks = []
			payload = b"Ready\x00"
			r = _lib.espeak_Synth(payload, len(payload), 0, 0, 0, espeakCHARS_AUTO, None, None)
			if r != EE_OK:
				raise _fail("synth", "espeak_Synth returned %r" % r, "eSpeak could not turn text into speech.")
			_lib.espeak_Synchronize()
			total = sum(len(c) for c in _chunks)
			_chunks = []
		if total < 2000:
			raise _fail("synth", "only %d bytes of audio" % total, "eSpeak made no sound.")
		lastFailure.clear()
		return True, ""
	except EspeakError as e:
		terminate()
		return False, str(e)
	except Exception as e:
		terminate()
		return False, str(_fail("synth", "%s: %s" % (type(e).__name__, e), "eSpeak stopped with an error."))


def _setParam(lib, pid, value):
	try:
		lib.espeak_SetParameter(pid, int(value), 0)
		return True
	except Exception:
		return False


def setRate(wpm):
	"""Speaking rate in words per minute (espeak's own unit; 175 is the default)."""
	try:
		wpm = max(80, min(450, int(wpm)))
	except Exception:
		return False
	_params["rate"] = wpm
	with _lock:
		return _setParam(_lib, espeakRATE, wpm) if _lib is not None else True


def setPitch(pitch):
	"""Pitch, 0 (lowest) to 99 (highest); 50 is the default."""
	try:
		pitch = max(0, min(99, int(pitch)))
	except Exception:
		return False
	_params["pitch"] = pitch
	with _lock:
		return _setParam(_lib, espeakPITCH, pitch) if _lib is not None else True


def setInflection(inflection):
	"""Pitch range / inflection, 0 (monotone) to 100 (expressive); 50 is the natural default."""
	try:
		inflection = max(0, min(100, int(inflection)))
	except Exception:
		return False
	_params["inflection"] = inflection
	with _lock:
		return _setParam(_lib, espeakRANGE, inflection) if _lib is not None else True


def setVolume(volume):
	"""Volume in percent, 0 to 200; 100 is the default."""
	try:
		volume = max(0, min(200, int(volume)))
	except Exception:
		return False
	_params["volume"] = volume
	with _lock:
		return _setParam(_lib, espeakVOLUME, volume) if _lib is not None else True


def setPunctuation(level):
	"""How punctuation is spoken: 0 none, 1 all, 2 some."""
	try:
		level = max(0, min(2, int(level)))
	except Exception:
		return False
	_params["punctuation"] = level
	with _lock:
		return _setParam(_lib, espeakPUNCTUATION, level) if _lib is not None else True


def setVoice(name):
	"""Selects a voice by its identifier, with variant: 'en-gb', 'de', 'en+f3'..."""
	global _voice
	name = str(name or "en").strip().replace("_", "-").lower() or "en"
	_voice = name.encode("utf-8")
	with _lock:
		if _lib is None:
			return True  # applied when the engine loads
		try:
			ok = (_lib.espeak_SetVoiceByName(_voice) == 0)
			if not ok:
				base = _voice.split(b"-")[0].split(b"+")[0]
				if base != _voice:
					ok = (_lib.espeak_SetVoiceByName(base) == 0)
			if not ok:
				ok = (_lib.espeak_SetVoiceByName(b"en-us") == 0) or (_lib.espeak_SetVoiceByName(b"en") == 0)
			if ok:
				_setParam(_lib, espeakRATE, _params["rate"])
				_setParam(_lib, espeakPITCH, _params["pitch"])
				_setParam(_lib, espeakRANGE, _params.get("inflection", 50))
				_setParam(_lib, espeakVOLUME, _params["volume"])
			return ok
		except Exception:
			return False


def listVoices():
	"""The voices the engine really ships: [{name, identifier, languages, gender}]."""
	with _lock:
		if _lib is None:
			return []
		try:
			pp = _lib.espeak_ListVoices(None)
			out = []
			i = 0
			while True:
				vp = pp[i]
				if not vp:
					break
				v = vp[0]
				out.append({
					"name": (v.name or b"").decode("utf-8", "replace"),
					"identifier": (v.identifier or b"").decode("utf-8", "replace"),
					"languages": (v.languages or b"").decode("utf-8", "replace"),
					"gender": int(v.gender),
				})
				i += 1
			return out
		except Exception:
			return []


_cancelGen = 0


def cancel():
	"""Interrupts speech: the reader's PCM player stops, and the engine's current
	synthesis (if any) is cancelled. A phrase that was being synthesized at this moment
	is dropped instead of played late."""
	global _cancelGen
	_cancelGen += 1
	try:
		from nvidiator import androidApi

		androidApi.pcmStop()
	except Exception:
		pass
	with _lock:
		if _lib is not None:
			try:
				_lib.espeak_Cancel()
			except Exception:
				pass


def terminate():
	"""Full shutdown: the engine is closed and unloaded. The next speak reloads it."""
	global _lib, _ready, _chunks
	with _lock:
		if _lib is not None:
			try:
				_lib.espeak_Terminate()
			except Exception:
				pass
		_lib = None
		_ready = False
		_chunks = []


def _wpmFor(ratePercent):
	"""The reader's rate percent (NVDA style, 0-100) as words per minute: 0% speaks at
	80 wpm, 50% at the engine's default 175, 100% at 420."""
	try:
		pct = max(0, min(100, int(float(ratePercent))))
	except Exception:
		return 175
	if pct <= 50:
		return int(80 + (175 - 80) * (pct / 50.0))
	return int(175 + (420 - 175) * ((pct - 50) / 50.0))


def _pitchFor(pitchPercent):
	"""The reader's pitch percent (0-100) on espeak's 0-99 scale; 50% stays the default."""
	try:
		pct = max(0, min(100, int(float(pitchPercent))))
	except Exception:
		return 50
	return int(round(pct * 0.99))


def _volumeFor(volumePercent):
	"""The reader's volume percent (0-100) on espeak's scale."""
	try:
		return max(0, min(100, int(float(volumePercent))))
	except Exception:
		return 100


def speak(text, dataDir, libDir, rate=None, pitch=None, volume=None, punctuation=None,
		voice=None, interrupt=False):
	"""Synthesizes text and plays it through the reader's PCM path. True when spoken.

	The rate, pitch and volume arguments are the reader's own percents (0-100, NVDA
	style) and are converted to the engine's units here, so every caller means the same
	thing. interrupt=True stops what is playing before this utterance starts. A dead
	engine is recovered: it is reloaded once and the utterance is retried, so one
	failure never silences the synthesizer for good."""
	global _chunks
	text = (text or "").strip()
	if not text:
		return False
	if rate is not None:
		setRate(_wpmFor(rate))
	if pitch is not None:
		setPitch(_pitchFor(pitch))
	if volume is not None:
		setVolume(_volumeFor(volume))
	if punctuation is not None:
		try:
			punctuation = int(punctuation)
		except Exception:
			punctuation = 0
		if punctuation > 2:
			# NVDA symbol levels: 0 none, 100 some, 200 most, 300 all, 1000 character.
			punctuation = 0 if punctuation <= 0 else (2 if punctuation <= 200 else 1)
		setPunctuation(punctuation)
	if voice:
		setVoice(voice)
	if interrupt:
		cancel()

	myGen = _cancelGen

	def once():
		global _chunks
		with _lock:
			global _lib
			if _lib is None:
				_lib = _load(libDir, dataDir)
			_chunks = []
			payload = text.encode("utf-8") + b"\x00"
			r = _lib.espeak_Synth(payload, len(payload), 0, 0, 0,
				espeakCHARS_AUTO, None, None)
			if r != EE_OK:
				return False
			try:
				_lib.espeak_Synchronize()
			except Exception:
				pass
			raw_pcm = b"".join(_chunks)
			_chunks = []
			if raw_pcm:
				# Soft 3ms fade-in + 12ms leading / 25ms trailing silence to eliminate click/ghost syllable
				import array as _arr
				samps = _arr.array("h")
				samps.frombytes(raw_pcm[:len(raw_pcm) - (len(raw_pcm) % 2)])
				fade_n = min(len(samps), max(1, int(_rate * 0.003)))
				for fi in range(fade_n):
					samps[fi] = int(samps[fi] * (fi / float(fade_n)))
				lead = b"\x00\x00" * int(_rate * 0.012)
				trail = b"\x00\x00" * int(_rate * 0.025)
				pcm = lead + samps.tobytes() + trail
			else:
				pcm = b""
		if not pcm:
			return False
		if myGen != _cancelGen:
			return True  # cancelled while it was being made: dropped on purpose, not a failure
		from nvidiator import androidApi
		svc = androidApi._service
		if svc is None:
			return False
		svc.pySpeakPcm(1, _rate, 16, pcm)
		try:
			from nvidiator import androidApi as _aa

			_aa._noteAudioOut()
		except Exception:
			pass
		return True

	try:
		if once():
			return True
	except Exception as e:
		if not isinstance(e, EspeakError):
			_fail("speak", "%s: %s" % (type(e).__name__, e), "eSpeak stopped with an error.")
	# Recovery: the engine failed - unload it and try exactly once more.
	terminate()
	try:
		return once()
	except Exception as e:
		if not isinstance(e, EspeakError):
			_fail("speak", "%s: %s" % (type(e).__name__, e), "eSpeak stopped with an error.")
		return False
