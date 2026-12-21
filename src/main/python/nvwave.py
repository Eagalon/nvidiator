# Nvidiator Android: NVDA's nvwave for add-ons. WavePlayer and playWaveFile really play,
# through one Android AudioTrack for each player (2.7). Wave files of 8, 16, 24 and 32 bits,
# float, mono or stereo, at any sample rate are read here and played on worker threads.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
import array
import enum
import os
import struct
import sys
import threading
import weakref
import time
import queue

from extensionPoints import Decider
from nvidiator import androidApi as _a

#: Lets add-ons stop a wave file from playing (return False), as in NVDA.
decide_playWaveFile = Decider()

WAVE_FORMAT_PCM = 1
WAVE_FORMAT_IEEE_FLOAT = 3
WAVE_FORMAT_EXTENSIBLE = 0xFFFE


class AudioPurpose(enum.Enum):
	SPEECH = enum.auto()
	SOUNDS = enum.auto()


class SoundLoadError(Exception):
	"""A sound could not be read. The text is in simple words."""


def toPcm16(data, channels=2, bits=16, fmt=WAVE_FORMAT_PCM):
	"""Any wave sample data to little-endian signed 16-bit PCM with 1 or 2 channels.
	Returns (bytes, channels)."""
	data = bytes(data)
	channels = max(1, int(channels or 1))
	bits = int(bits or 16)
	bytesPer = max(bits // 8, 1)
	frame = bytesPer * channels
	data = data[:len(data) - (len(data) % frame)]
	if fmt == WAVE_FORMAT_IEEE_FLOAT or (bits in (32, 64) and fmt == WAVE_FORMAT_IEEE_FLOAT):
		code = "f" if bits == 32 else "d"
		arr = array.array(code)
		arr.frombytes(data)
		if sys.byteorder != "little":
			arr.byteswap()
		out = array.array("h", [32767 if v >= 1.0 else (-32768 if v <= -1.0 else int(v * 32767)) for v in arr])
		pcm = out.tobytes()
	elif bits == 16:
		pcm = data
	elif bits == 8:
		pcm = array.array("h", [(b - 128) << 8 for b in data]).tobytes()
	elif bits == 24:
		n = len(data) // 3
		b = bytearray(n * 2)
		b[0::2] = data[1::3]
		b[1::2] = data[2::3]
		pcm = bytes(b)
	elif bits == 32:
		n = len(data) // 4
		b = bytearray(n * 2)
		b[0::2] = data[2::4]
		b[1::2] = data[3::4]
		pcm = bytes(b)
	else:
		raise SoundLoadError("This sound uses %d bits, which the phone cannot play." % bits)
	if channels > 2:
		arr = array.array("h")
		arr.frombytes(pcm)
		out = array.array("h")
		for i in range(0, len(arr), channels):
			out.append(arr[i])
			out.append(arr[i + 1])
		pcm = out.tobytes()
		channels = 2
	return pcm, channels


def readWave(source):
	"""Reads a wave file (a path, or the bytes of one). Returns (pcm16 bytes, channels, rate).
	Handles PCM 8/16/24/32 bit, float 32/64 bit and the extensible header."""
	if isinstance(source, (bytes, bytearray)):
		raw = bytes(source)
	else:
		try:
			with open(source, "rb") as f:
				raw = f.read()
		except OSError as e:
			raise SoundLoadError("The sound file cannot be opened: %s" % (e.strerror or e))
	if len(raw) < 12 or raw[:4] not in (b"RIFF", b"RIFX") or raw[8:12] != b"WAVE":
		raise SoundLoadError("This is not a wave sound file.")
	pos = 12
	fmt = None
	pcm = None
	while pos + 8 <= len(raw):
		cid = raw[pos:pos + 4]
		size = struct.unpack("<I", raw[pos + 4:pos + 8])[0]
		body = raw[pos + 8:pos + 8 + size]
		if cid == b"fmt " and len(body) >= 16:
			tag, ch, rate, _br, _ba, bits = struct.unpack("<HHIIHH", body[:16])
			if tag == WAVE_FORMAT_EXTENSIBLE and len(body) >= 26:
				tag = struct.unpack("<H", body[24:26])[0]
			fmt = (tag, ch, rate, bits)
		elif cid == b"data":
			pcm = body
			break
		pos += 8 + size + (size & 1)
	if fmt is None or pcm is None:
		raise SoundLoadError("The sound file is damaged.")
	tag, ch, rate, bits = fmt
	if tag not in (WAVE_FORMAT_PCM, WAVE_FORMAT_IEEE_FLOAT):
		raise SoundLoadError("This wave file is compressed (type %d). The phone player cannot read it." % tag)
	if not 1 <= ch <= 8 or rate < 1000:
		raise SoundLoadError("The sound file is damaged.")
	out, outCh = toPcm16(pcm, ch, bits, tag)
	return out, outCh, rate


_players = weakref.WeakSet()
_playersLock = threading.Lock()


class WavePlayer:
	"""NVDA's raw PCM player. The samples are converted to 16-bit and played by their own
	Android AudioTrack. feed() returns at once; a worker thread hands the audio to the phone.
	idle() and sync() wait until it has finished. The NVDA sound volume setting is applied by the app."""

	def __init__(self, channels=2, samplesPerSec=44100, bitsPerSample=16, outputDevice=None,
			wantDucking=False, purpose=AudioPurpose.SOUNDS, buffered=False, wFormatTag=WAVE_FORMAT_PCM, *args, **kwargs):
		self.channels = int(channels)
		self.samplesPerSec = int(samplesPerSec)
		self.bitsPerSample = int(bitsPerSample)
		self.wFormatTag = wFormatTag if isinstance(wFormatTag, int) else WAVE_FORMAT_PCM
		if kwargs.get("format") == WAVE_FORMAT_IEEE_FLOAT:
			self.wFormatTag = WAVE_FORMAT_IEEE_FLOAT
		self.purpose = purpose
		self._waveout = None  # kept for Windows-style add-ons (soundSplitter reads it)
		self._handle = -1
		self._outChannels = 1 if self.channels == 1 else 2
		self._vol = [1.0, 1.0]
		self._lock = threading.RLock()
		self._gen = 0
		self._endTime = 0.0
		self._pausedAt = None
		self._timers = []
		self._queue = queue.Queue()
		self._worker = None
		self._closed = False
		self._writing = False
		self.lastError = ""
		with _playersLock:
			_players.add(self)

	# -- opening ---------------------------------------------------------------------------
	def open(self, *args, **kwargs):
		"""Opens the phone player now (it also opens by itself on the first feed)."""
		with self._lock:
			if self._handle >= 0:
				return True
			h = _a.pcmOpen(self._outChannels, self.samplesPerSec)
			if h < 0:
				self.lastError = "The phone could not open its sound output."
				return False
			self._handle = h
			_a.pcmVolume(h, self._vol[0], self._vol[1])
			return True

	def _ensureWorker(self):
		if self._worker is None or not self._worker.is_alive():
			self._worker = threading.Thread(target=self._run, name="WavePlayer", daemon=True)
			self._worker.start()

	def _run(self):
		while True:
			item = self._queue.get()
			if item is None:
				return
			gen, pcm = item
			with self._lock:
				if gen != self._gen or self._closed:
					continue
				if not self.open():
					continue
				h = self._handle
			self._writing = True
			try:
				_a.pcmWrite(h, pcm)
			except Exception as e:
				self.lastError = str(e)
			finally:
				self._writing = False

	# -- NVDA's API ------------------------------------------------------------------------
	def feed(self, data, size=None, onDone=None):
		"""Plays raw PCM bytes in the format given to __init__. onDone fires when the
		sound has finished, as NVDA's own player does."""
		if data is None:
			return
		if size is not None:
			data = bytes(data)[:size]
		data = bytes(data)
		if not data or self._closed:
			return
		pcm, ch = toPcm16(data, self.channels, self.bitsPerSample, self.wFormatTag)
		if self.channels > 2:
			ch = 2
		if ch != self._outChannels:
			self._outChannels = ch
		seconds = len(pcm) / float(max(ch, 1) * 2 * max(self.samplesPerSec, 1))
		with self._lock:
			now = time.monotonic()
			start = max(now, self._endTime)
			self._endTime = start + seconds
			gen = self._gen
			self._queue.put((gen, pcm))
			self._ensureWorker()
			if onDone is not None:
				delay = max(self._endTime - now, 0) + 0.02

				def fire(g=gen):
					if g == self._gen and not self._closed:
						try:
							onDone()
						except Exception:
							pass
				t = threading.Timer(delay, fire)
				t.daemon = True
				self._timers.append(t)
				t.start()

	def _wait(self, timeout=None):
		gen = self._gen
		limit = None if timeout is None else time.monotonic() + timeout
		while gen == self._gen and not self._closed:
			if self._pausedAt is None and not self._writing and time.monotonic() >= self._endTime and self._queue.empty():
				return
			if limit is not None and time.monotonic() > limit:
				return
			time.sleep(0.01)

	def idle(self):
		"""Waits until everything fed has finished playing."""
		self._wait()

	def sync(self):
		self._wait()

	def stop(self):
		"""Stops at once and drops what was waiting."""
		with self._lock:
			self._gen += 1
			self._endTime = 0.0
			self._pausedAt = None
			for t in self._timers:
				t.cancel()
			self._timers = []
			while True:
				try:
					self._queue.get_nowait()
				except queue.Empty:
					break
			h = self._handle
		if h >= 0:
			_a.pcmStopH(h)

	def pause(self, switch):
		with self._lock:
			if switch and self._pausedAt is None:
				self._pausedAt = time.monotonic()
			elif not switch and self._pausedAt is not None:
				self._endTime += time.monotonic() - self._pausedAt
				self._pausedAt = None
			h = self._handle
		if h >= 0:
			_a.pcmPauseH(h, switch)

	def setVolume(self, *, all=None, left=None, right=None):
		"""Levels from 0.0 to 1.0, as in NVDA."""
		if all is not None:
			left = right = all
		if left is not None:
			self._vol[0] = max(0.0, min(1.0, float(left)))
		if right is not None:
			self._vol[1] = max(0.0, min(1.0, float(right)))
		if self._handle >= 0:
			_a.pcmVolume(self._handle, self._vol[0], self._vol[1])

	def setChannelVolume(self, channel, volume):
		if channel not in (0, 1):
			raise ValueError("channel must be 0 or 1")
		self.setVolume(left=volume) if channel == 0 else self.setVolume(right=volume)

	def setPitch(self, ratio):
		"""Plays faster (higher) or slower (lower). 1.0 is normal."""
		if self._handle >= 0:
			_a.pcmPitch(self._handle, ratio)

	def enableTrimmingLeadingSilence(self, enable):
		return None

	def close(self):
		with self._lock:
			if self._closed:
				return
			self._closed = True
			self._gen += 1
			for t in self._timers:
				t.cancel()
			self._timers = []
			h, self._handle = self._handle, -1
		self._queue.put(None)
		if h >= 0:
			_a.pcmCloseH(h)
		with _playersLock:
			_players.discard(self)

	def __del__(self):
		try:
			if not self._closed and self._handle >= 0:
				_a.pcmCloseH(self._handle)
		except Exception:
			pass


class _OneShot:
	"""One wave file playing on its own player, optionally looping."""

	def __init__(self, pcm, channels, rate, left, right, loop=False, speech=False, kind="file"):
		self.pcm, self.channels, self.rate = pcm, channels, rate
		self.left, self.right, self.loop, self.speech, self.kind = left, right, loop, speech, kind
		self.stopped = False
		self.done = threading.Event()
		self.player = None

	def run(self):
		try:
			p = self.player = WavePlayer(self.channels, self.rate, 16)
			p.setVolume(left=self.left, right=self.right)
			while not self.stopped:
				p.feed(self.pcm)
				p.idle()
				if not self.loop:
					if not self.stopped:
						time.sleep(0.35)
					break
			p.close()
		finally:
			self.done.set()
			with _activeLock:
				_active.discard(self)

	def stop(self):
		self.stopped = True
		p = self.player
		if p is not None:
			p.stop()
			p.close()
		self.done.set()


_active = set()
_activeLock = threading.Lock()


def stopAll(kind=None, speechOnly=False):
	"""Stops every wave playing from playWaveFile / winsound. kind limits it to one source."""
	with _activeLock:
		items = [s for s in _active if (kind is None or s.kind == kind) and (not speechOnly or s.speech)]
	for s in items:
		s.stop()
	return len(items)


def cancelSpeechWaves():
	"""Called when speech is cancelled: wave files started by speech commands stop."""
	return stopAll(speechOnly=True)


def isPlaying(kind=None):
	with _activeLock:
		return any(kind is None or s.kind == kind for s in _active)


def playPcm(pcm, channels, rate, left=1.0, right=1.0, asynchronous=True, loop=False, speech=False, kind="file"):
	s = _OneShot(pcm, channels, rate, left, right, loop, speech, kind)
	with _activeLock:
		_active.add(s)
	if asynchronous:
		threading.Thread(target=s.run, name="PlayWave", daemon=True).start()
	else:
		s.run()
	return s


def _percent(v):
	if v is None:
		return 1.0
	return max(0.0, min(1.0, float(v) / 100.0))


def playWaveFile(fileName, asynchronous=True, isSpeechWaveFileCommand=False, left=None, right=None, **kwargs):
	"""Plays a wave file. NVDA's own sounds play by name; a wave file from an add-on plays
	from its path, read here and played on a worker thread (any sample rate, 8/16/24/32-bit,
	float, mono or stereo). left and right are stereo volumes in percent, so spatial audio keeps
	its direction. Returns None."""
	if not decide_playWaveFile.decide(fileName=fileName, asynchronous=asynchronous, isSpeechWaveFileCommand=isSpeechWaveFileCommand):
		return None
	path = str(fileName)
	if not os.path.isfile(path):
		alt = path.replace("\\", "/")
		if os.path.isfile(alt):
			path = alt
	if os.path.isfile(path):
		try:
			pcm, ch, rate = readWave(path)
		except SoundLoadError as e:
			# a format the phone's own decoder may still know (for example compressed wave)
			try:
				_a.playFileStereo(path, 100 if left is None else left, 100 if right is None else right)
				return None
			except Exception:
				raise
		playPcm(pcm, ch, rate, _percent(left), _percent(right), asynchronous, False, isSpeechWaveFileCommand, "file")
		return None
	_a.nvwave.playWaveFile(fileName)
	return None


def playFile(path, **kwargs):
	return playWaveFile(path, **kwargs)


def stopPlayback():
	stopAll()


def getOutputDeviceNames():
	return ["Default"]


def outputDeviceNameToID(name, useDefaultIfInvalid=False):
	return -1


def outputDeviceIDToName(ID):
	return "Default"
