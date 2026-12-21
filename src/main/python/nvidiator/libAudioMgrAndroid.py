# Nvidiator Android: real Android AudioManager backend for NVDA's Audio Manager add-on (LibAudioMgr.dll).
# Maps Windows audio sessions to Android's real audio streams (Media, Ring, Notification, Alarm,
# Accessibility, Voice Call) and playback/recording devices to Phone Speaker & Microphone.
# Covered by the GNU General Public License, version 2.
import ctypes
import json


_DEFAULT_STREAMS = [
	{"id": 3, "name": "Media", "volume": 80, "mute": False},
	{"id": 10, "name": "NVDA / Accessibility", "volume": 100, "mute": False},
	{"id": 2, "name": "Ringtone", "volume": 75, "mute": False},
	{"id": 5, "name": "Notifications", "volume": 75, "mute": False},
	{"id": 4, "name": "Alarm", "volume": 85, "mute": False},
	{"id": 0, "name": "Voice Call", "volume": 80, "mute": False},
]


def _svc():
	try:
		from nvidiator import androidApi
		return getattr(androidApi, "_service", None)
	except Exception:
		return None


def _readStreams():
	s = _svc()
	if s is not None and hasattr(s, "pyAudioGetStreams"):
		try:
			raw = s.pyAudioGetStreams()
			if raw:
				return json.loads(str(raw))
		except Exception:
			pass
	return _DEFAULT_STREAMS


def _writeWstr(buf, maxLen, text):
	if buf is None:
		return 0
	s = str(text or "")
	try:
		n = int(maxLen.value if hasattr(maxLen, "value") else maxLen)
		if n > 0:
			s = s[: max(0, n - 1)]
	except Exception:
		pass
	try:
		buf.value = s
	except Exception:
		try:
			raw = (s + "\x00").encode("utf-16-le")
			ctypes.memmove(buf, raw, len(raw))
		except Exception:
			pass
	return len(s)


def _val(x, default=0):
	if x is None:
		return default
	return int(x.value if hasattr(x, "value") else x)


class _Func:
	def __init__(self, fn):
		self._fn = fn
		self.argtypes = None
		self.args = None
		self.argstype = None
		self.restype = None

	def __call__(self, *a):
		return self._fn(*a)


class LibAudioMgrAndroid:
	"""Drop-in replacement for Audio Manager's LibAudioMgr.dll backed by Android AudioManager."""

	def __init__(self):
		self._playbackDevices = ["Phone Speaker / Default Output"]
		self._recordingDevices = ["Phone Microphone"]
		self._playbackVol = 80
		self._playbackMute = False
		self._recVol = 100
		self._recMute = False
		self._windowMute = False

		self.LAM_Initialize = _Func(lambda: 1)
		self.LAM_Uninitialize = _Func(lambda: 1)

		self.LAM_GetPlaybackDeviceCount = _Func(lambda: len(self._playbackDevices))
		self.LAM_GetPlaybackDeviceName = _Func(self._getPlaybackName)
		self.LAM_GetPlaybackDeviceVolume = _Func(self._getPlaybackVol)
		self.LAM_SetPlaybackDeviceVolume = _Func(self._setPlaybackVol)
		self.LAM_GetPlaybackDeviceMute = _Func(self._getPlaybackMute)
		self.LAM_SetPlaybackDeviceMute = _Func(self._setPlaybackMute)
		self.LAM_GetDefaultPlaybackDevice = _Func(lambda: 0)
		self.LAM_SetDefaultPlaybackDevice = _Func(lambda idx=0: 1)

		self.LAM_GetRecordingDeviceCount = _Func(lambda: len(self._recordingDevices))
		self.LAM_GetRecordingDeviceName = _Func(self._getRecName)
		self.LAM_GetRecordingDeviceVolume = _Func(lambda idx=0: self._recVol)
		self.LAM_SetRecordingDeviceVolume = _Func(self._setRecVol)
		self.LAM_GetRecordingDeviceMute = _Func(self._getRecMute)
		self.LAM_SetRecordingDeviceMute = _Func(self._setRecMute)
		self.LAM_GetDefaultRecordingDevice = _Func(lambda: 0)
		self.LAM_SetDefaultRecordingDevice = _Func(lambda idx=0: 1)

		self.LAM_GetSessionCount = _Func(lambda: len(_readStreams()))
		self.LAM_GetSessionName = _Func(self._getSessionName)
		self.LAM_GetSessionVolume = _Func(self._getSessionVol)
		self.LAM_SetSessionVolume = _Func(self._setSessionVol)
		self.LAM_GetSessionMute = _Func(self._getSessionMute)
		self.LAM_SetSessionMute = _Func(self._setSessionMute)
		self.LAM_GetSessionPlaybackDevice = _Func(lambda idx=0: 0)
		self.LAM_SetSessionPlaybackDevice = _Func(lambda sIdx=0, dIdx=0: 1)
		self.LAM_GetSessionRecordingDevice = _Func(lambda idx=0: 0)
		self.LAM_SetSessionRecordingDevice = _Func(lambda sIdx=0, dIdx=0: 1)
		self.LAM_ResetAllSessionDevice = _Func(lambda: 1)
		self.LAM_SetWindowMute = _Func(self._setWindowMute)
		self.LAM_GetWindowMute = _Func(lambda hwnd=0: int(self._windowMute))

	def _getPlaybackName(self, idx, buf, maxLen):
		i = _val(idx)
		name = self._playbackDevices[i] if 0 <= i < len(self._playbackDevices) else "Phone Speaker"
		return _writeWstr(buf, maxLen, name)

	def _getPlaybackVol(self, idx=0):
		streams = _readStreams()
		if streams:
			return int(streams[0].get("volume", self._playbackVol))
		return self._playbackVol

	def _setPlaybackVol(self, idx, vol):
		v = max(0, min(100, _val(vol)))
		self._playbackVol = v
		s = _svc()
		if s is not None and hasattr(s, "pyAudioSetStreamVolume"):
			try:
				s.pyAudioSetStreamVolume(3, v)
				return 1
			except Exception:
				pass
		_DEFAULT_STREAMS[0]["volume"] = v
		return 1

	def _getPlaybackMute(self, idx=0):
		streams = _readStreams()
		if streams:
			return 1 if streams[0].get("mute", False) else 0
		return 1 if self._playbackMute else 0

	def _setPlaybackMute(self, idx, mute):
		m = bool(_val(mute))
		self._playbackMute = m
		s = _svc()
		if s is not None and hasattr(s, "pyAudioSetStreamMute"):
			try:
				s.pyAudioSetStreamMute(3, m)
				return 1
			except Exception:
				pass
		_DEFAULT_STREAMS[0]["mute"] = m
		return 1

	def _getRecName(self, idx, buf, maxLen):
		i = _val(idx)
		name = self._recordingDevices[i] if 0 <= i < len(self._recordingDevices) else "Phone Microphone"
		return _writeWstr(buf, maxLen, name)

	def _setRecVol(self, idx, vol):
		self._recVol = max(0, min(100, _val(vol)))
		return 1

	def _getRecMute(self, idx=0):
		s = _svc()
		if s is not None and hasattr(s, "pyAudioGetMicMute"):
			try:
				return 1 if s.pyAudioGetMicMute() else 0
			except Exception:
				pass
		return 1 if self._recMute else 0

	def _setRecMute(self, idx, mute):
		m = bool(_val(mute))
		self._recMute = m
		s = _svc()
		if s is not None and hasattr(s, "pyAudioSetMicMute"):
			try:
				s.pyAudioSetMicMute(m)
				return 1
			except Exception:
				pass
		return 1

	def _getSessionName(self, idx, buf, maxLen):
		streams = _readStreams()
		i = _val(idx)
		name = streams[i]["name"] if 0 <= i < len(streams) else f"Stream {i}"
		return _writeWstr(buf, maxLen, name)

	def _getSessionVol(self, idx):
		streams = _readStreams()
		i = _val(idx)
		return int(streams[i]["volume"]) if 0 <= i < len(streams) else 80

	def _setSessionVol(self, idx, vol):
		streams = _readStreams()
		i = _val(idx)
		v = max(0, min(100, _val(vol)))
		if 0 <= i < len(streams):
			sid = int(streams[i]["id"])
			s = _svc()
			if s is not None and hasattr(s, "pyAudioSetStreamVolume"):
				try:
					s.pyAudioSetStreamVolume(sid, v)
					return 1
				except Exception:
					pass
			streams[i]["volume"] = v
		return 1

	def _getSessionMute(self, idx):
		streams = _readStreams()
		i = _val(idx)
		return (1 if streams[i]["mute"] else 0) if 0 <= i < len(streams) else 0

	def _setSessionMute(self, idx, mute):
		streams = _readStreams()
		i = _val(idx)
		m = bool(_val(mute))
		if 0 <= i < len(streams):
			sid = int(streams[i]["id"])
			s = _svc()
			if s is not None and hasattr(s, "pyAudioSetStreamMute"):
				try:
					s.pyAudioSetStreamMute(sid, m)
					return 1
				except Exception:
					pass
			streams[i]["mute"] = m
		return 1

	def _setWindowMute(self, hwnd, mute):
		m = bool(_val(mute))
		self._windowMute = m
		return self._setPlaybackMute(0, int(m))
