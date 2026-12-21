# Nvidiator Android: real pyaudiowpatch compatibility backed by Android AudioRecord.
# Enables Easy Sound Recorder and WASAPI loopback/microphone recording add-ons on Android.
# Covered by the GNU General Public License, version 2.
from pyaudio import (  # noqa: F401
	PyAudio as _BasePyAudio,
	Stream,
	paInt16,
	paInt32,
	paFloat32,
	paInt8,
	paUInt8,
	paContinue,
	paComplete,
	paAbort,
)

def get_sample_size(fmt):
	return {paInt8: 1, paUInt8: 1, paInt16: 2, paInt32: 4, paFloat32: 4}.get(fmt, 2)


paWASAPI = 13


class PyAudio(_BasePyAudio):
	def get_host_api_count(self):
		return 1

	def get_host_api_info_by_index(self, index):
		return {
			"index": 0,
			"type": paWASAPI,
			"name": "Android Audio (WASAPI compatible)",
			"deviceCount": 2,
			"defaultInputDevice": 0,
			"defaultOutputDevice": 1,
		}

	def get_host_api_info_by_type(self, host_api_type):
		return self.get_host_api_info_by_index(0)

	def get_device_count(self):
		return 2

	def get_device_info_by_index(self, device_index):
		if int(device_index) == 0:
			return {
				"index": 0,
				"name": "Phone Microphone",
				"hostApi": 0,
				"maxInputChannels": 1,
				"maxOutputChannels": 0,
				"defaultSampleRate": 44100.0,
				"isLoopbackDevice": False,
			}
		return {
			"index": 1,
			"name": "Phone Speaker [Loopback]",
			"hostApi": 0,
			"maxInputChannels": 2,
			"maxOutputChannels": 2,
			"defaultSampleRate": 44100.0,
			"isLoopbackDevice": True,
		}

	def get_device_info_by_host_api_device_index(self, host_api_index, host_api_device_index):
		return self.get_device_info_by_index(host_api_device_index)

	def get_default_input_device_info(self):
		return self.get_device_info_by_index(0)

	def get_default_output_device_info(self):
		return self.get_device_info_by_index(1)

	def get_loopback_device_info_generator(self):
		yield self.get_device_info_by_index(1)

	def get_default_wasapi_loopback(self):
		return self.get_device_info_by_index(1)

	def get_default_wasapi_device(self, *, d_out=False, d_in=False):
		return self.get_device_info_by_index(1 if d_out else 0)

	def get_wasapi_loopback_analogue_by_dict(self, info_dict):
		return self.get_device_info_by_index(1)

	def get_wasapi_loopback_analogue_by_index(self, index):
		return self.get_device_info_by_index(1)

	def get_sample_size(self, fmt):
		return get_sample_size(fmt)
