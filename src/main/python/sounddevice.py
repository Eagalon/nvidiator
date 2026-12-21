"""Real Android sounddevice compatibility layer backed by Android AudioRecord (mic)
and AudioTrack (nvwave.WavePlayer) for voice, dictation, and audio add-ons.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

import array
import threading
import time
from nvidiator import androidApi as _api
import nvwave


class PortAudioError(Exception):
	pass


class CallbackStop(Exception):
	pass


class CallbackAbort(Exception):
	pass


class _Default:
	samplerate = 16000
	channels = (1, 2)
	dtype = ("int16", "int16")
	device = (0, 1)
	latency = ("low", "low")
	blocksize = 1024


default = _Default()


def query_devices(device=None, kind=None):
	devs = [
		{
			"name": "Android Microphone",
			"index": 0,
			"hostapi": 0,
			"max_input_channels": 2,
			"max_output_channels": 0,
			"default_low_input_latency": 0.02,
			"default_low_output_latency": 0.0,
			"default_high_input_latency": 0.1,
			"default_high_output_latency": 0.0,
			"default_samplerate": 16000.0,
		},
		{
			"name": "Android Speaker",
			"index": 1,
			"hostapi": 0,
			"max_input_channels": 0,
			"max_output_channels": 2,
			"default_low_input_latency": 0.0,
			"default_low_output_latency": 0.02,
			"default_high_input_latency": 0.0,
			"default_high_output_latency": 0.1,
			"default_samplerate": 44100.0,
		},
	]
	if device is not None:
		if isinstance(device, int) and 0 <= device < len(devs):
			return devs[device]
		for d in devs:
			if str(device).lower() in d["name"].lower():
				return d
		return devs[0]
	if kind == "input":
		return devs[0]
	if kind == "output":
		return devs[1]
	return devs


class InputStream:
	"""Real microphone capture stream using Android AudioRecord."""

	def __init__(self, samplerate=16000, blocksize=1024, device=None, channels=1,
			dtype="int16", latency=None, extra_settings=None, callback=None, finished_callback=None):
		self.samplerate = int(samplerate or 16000)
		self.blocksize = int(blocksize or 1024)
		self.channels = int(channels or 1)
		self.dtype = dtype
		self.callback = callback
		self.finished_callback = finished_callback
		self._handle = -1
		self._active = False
		self._thread = None

	@property
	def active(self):
		return self._active

	@property
	def stopped(self):
		return not self._active

	def start(self):
		if self._active:
			return
		self._handle = _api.micOpen(self.samplerate, self.channels)
		self._active = True
		if self.callback is not None:
			self._thread = threading.Thread(target=self._loop, daemon=True, name="sd-input")
			self._thread.start()

	def _loop(self):
		chunk_bytes = max(256, self.blocksize * self.channels * 2)
		while self._active:
			raw = _api.micRead(self._handle, chunk_bytes) if self._handle >= 0 else bytes(chunk_bytes)
			if not raw:
				time.sleep(0.01)
				continue
			samples = array.array("h")
			samples.frombytes(raw[: len(raw) - (len(raw) % 2)])
			try:
				self.callback(samples, len(samples) // max(1, self.channels), None, None)
			except (CallbackStop, CallbackAbort):
				self._active = False
				break
			except Exception:
				pass
		if callable(self.finished_callback):
			try:
				self.finished_callback()
			except Exception:
				pass

	def read(self, frames):
		nbytes = int(frames) * self.channels * 2
		raw = _api.micRead(self._handle, nbytes) if self._handle >= 0 else bytes(nbytes)
		samples = array.array("h")
		samples.frombytes(raw[: len(raw) - (len(raw) % 2)])
		return samples, False

	def stop(self):
		self._active = False
		if self._handle >= 0:
			_api.micClose(self._handle)
			self._handle = -1

	def close(self):
		self.stop()

	def __enter__(self):
		self.start()
		return self

	def __exit__(self, *exc):
		self.close()
		return False


class OutputStream:
	"""Real audio playback stream backed by nvwave.WavePlayer (Android AudioTrack)."""

	def __init__(self, samplerate=44100, blocksize=1024, device=None, channels=2,
			dtype="int16", latency=None, extra_settings=None, callback=None, finished_callback=None):
		self.samplerate = int(samplerate or 44100)
		self.blocksize = int(blocksize or 1024)
		self.channels = int(channels or 2)
		self.dtype = dtype
		self.callback = callback
		self.finished_callback = finished_callback
		self._player = nvwave.WavePlayer(channels=self.channels, samplesPerSec=self.samplerate, bitsPerSample=16)
		self._active = False

	def start(self):
		self._player.open()
		self._active = True

	def write(self, data):
		if isinstance(data, (bytes, bytearray)):
			raw = bytes(data)
		elif hasattr(data, "tobytes"):
			raw = data.tobytes()
		else:
			raw = array.array("h", [int(x) for x in data]).tobytes()
		self._player.feed(raw)

	def stop(self):
		self._active = False
		self._player.stop()

	def close(self):
		self._active = False
		self._player.close()

	def __enter__(self):
		self.start()
		return self

	def __exit__(self, *exc):
		self.close()
		return False


class Stream(InputStream):
	"""Duplex stream supporting both microphone read and speaker write."""

	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		self._out = OutputStream(samplerate=self.samplerate, channels=self.channels)

	def write(self, data):
		self._out.write(data)

	def close(self):
		super().close()
		self._out.close()


_lastPlayer = None


def play(data, samplerate=None, blocking=False, **kwargs):
	global _lastPlayer
	sr = int(samplerate or default.samplerate)
	raw = data.tobytes() if hasattr(data, "tobytes") else bytes(data)
	p = nvwave.WavePlayer(channels=1, samplesPerSec=sr, bitsPerSample=16)
	_lastPlayer = p
	p.feed(raw)
	if blocking:
		p.idle()


def rec(frames, samplerate=None, channels=None, dtype="int16", blocking=False, **kwargs):
	sr = int(samplerate or default.samplerate)
	ch = int(channels or 1)
	with InputStream(samplerate=sr, channels=ch, dtype=dtype) as st:
		data, _ = st.read(frames)
		return data


def wait():
	if _lastPlayer is not None:
		_lastPlayer.idle()


def stop():
	if _lastPlayer is not None:
		_lastPlayer.stop()
