# Nvidiator Android: NVDA's typed Windows API bindings. The ctypes structures and
# enumerations are the real definitions - add-ons build on them directly (argtypes
# declarations, property keys). The functions themselves have no hardware behind them
# on a phone, so each one answers 0, the Windows "call failed" answer, and the add-on's
# own error paths take over.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.


def __getattr__(name):
	# Any binding this package does not carry answers as a stand-in, the same way the
	# lenient modules do.
	from nvidiator.compat import Stub

	stub = Stub("winBindings." + name)
	globals()[name] = stub
	return stub
