# Nvidiator Android: NVDA 2025+ winBindings.advapi32 compatibility.
# Covered by the GNU General Public License, version 2.
import ctypes

dll = getattr(getattr(ctypes, "windll", None), "advapi32", None)

def __getattr__(attr):
	global dll
	if dll is None:
		dll = getattr(getattr(ctypes, "windll", None), "advapi32", None)
	if dll is not None and hasattr(dll, attr):
		return getattr(dll, attr)
	raise AttributeError(attr)
