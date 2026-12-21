# Nvidiator Android: NVDA's NVDAHelper for add-ons. The native helper library is Windows
# code; the pieces add-ons actually call are the tone generator and a few trackers, which
# map onto Android speech and tones here.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.


def generateBeep(start, length, freq, right=50, left=50, volume=None, **kwargs):
	"""NVDA's native beep generator: one tone of the given length in milliseconds."""
	try:
		import tones

		tones.beep(float(freq), int(length), left=int(left), right=int(right))
	except Exception:
		pass


class LocalLib:
	"""The handle to NVDA's native library. The functions it exposes are Windows-only; each
	call answers success so add-ons' checks keep working."""

	def __getattr__(self, name):
		def _nothing(*args, **kwargs):
			return 1

		return _nothing


localLib = LocalLib()
remoteLib = LocalLib()
NVDAProcesses = []
binaryFilename = "nvdaHelper"
dllLib = None


def __getattr__(name):
	"""Anything else answers a function that does nothing and reports success."""
	if name.startswith("__") and name.endswith("__"):
		raise AttributeError(name)

	def _nothing(*args, **kwargs):
		return 1

	return _nothing
