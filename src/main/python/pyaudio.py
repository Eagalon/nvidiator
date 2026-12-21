"""Real Android PyAudio compatibility layer backed by Android AudioRecord (mic)
and AudioTrack (nvwave.WavePlayer).
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

from nvidiator import androidApi as _api
import nvwave

paFloat32 = 1
paInt32 = 2
paInt24 = 4
paInt16 = 8
paInt8 = 16
paUInt8 = 32
paCustomFormat = 65536
paContinue = 0
paComplete = 1
paAbort = 2


class Stream:
	def __init__(self, pa, rate=16000, channels=1, format=paInt16, input=False, output=False,
			frames_per_buffer=1024, start=True, **kwargs):
		self._pa = pa
		self._rate = int(rate or 16000)
		self._channels = int(channels or 1)
		self._format = format
		self._is_input = bool(input)
		self._is_output = bool(output)
		self._frames = int(frames_per_buffer or 1024)
		self._mic = -1
		self._player = None
		self._active = False
		if start:
			self.start_stream()

	def start_stream(self):
		if self._is_input and self._mic < 0:
			self._mic = _api.micOpen(self._rate, self._channels)
		if self._is_output and self._player is None:
			bits = 32 if self._format in (paFloat32, paInt32) else (8 if self._format in (paInt8, paUInt8) else 16)
			fmt = nvwave.WAVE_FORMAT_IEEE_FLOAT if self._format == paFloat32 else nvwave.WAVE_FORMAT_PCM
			self._player = nvwave.WavePlayer(channels=self._channels, samplesPerSec=self._rate, bitsPerSample=bits, wFormatTag=fmt)
			self._player.open()
		self._active = True

	def stop_stream(self):
		self._active = False
		if self._mic >= 0:
			_api.micClose(self._mic)
			self._mic = -1
		if self._player is not None:
			self._player.stop()

	def is_active(self):
		return self._active

	def is_stopped(self):
		return not self._active

	def read(self, num_frames, exception_on_overflow=True):
		nbytes = int(num_frames) * self._channels * 2
		if self._mic >= 0:
			return _api.micRead(self._mic, nbytes)
		return bytes(nbytes)

	def write(self, frames, num_frames=None, exception_on_underflow=False):
		if self._player is not None and frames:
			self._player.feed(bytes(frames))

	def close(self):
		self.stop_stream()
		if self._player is not None:
			self._player.close()
			self._player = None


class PyAudio:
	def get_device_count(self):
		return 2

	def get_host_api_count(self):
		return 1

	def get_default_input_device_info(self):
		return {"index": 0, "name": "Android Microphone", "maxInputChannels": 2, "maxOutputChannels": 0, "defaultSampleRate": 16000.0}

	def get_default_output_device_info(self):
		return {"index": 1, "name": "Android Speaker", "maxInputChannels": 0, "maxOutputChannels": 2, "defaultSampleRate": 44100.0}

	def get_device_info_by_index(self, idx):
		return self.get_default_input_device_info() if int(idx) == 0 else self.get_default_output_device_info()

	def get_sample_size(self, format):
		return {paInt8: 1, paUInt8: 1, paInt16: 2, paInt24: 3, paInt32: 4, paFloat32: 4}.get(format, 2)

	def open(self, *args, **kwargs):
		return Stream(self, *args, **kwargs)

	def terminate(self):
		pass
