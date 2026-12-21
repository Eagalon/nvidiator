# Nvidiator Android: NVDA 2025+ winBindings.user32 compatibility.
# Covered by the GNU General Public License, version 2.
import ctypes
from nvidiator import winApi

dll = getattr(getattr(ctypes, "windll", None), "user32", None)

def __getattr__(attr):
	global dll
	if dll is None:
		dll = getattr(getattr(ctypes, "windll", None), "user32", None)
	if dll is not None and hasattr(dll, attr):
		return getattr(dll, attr)
	raise AttributeError(attr)
GetKeyState = winApi.getKeyState
GetAsyncKeyState = winApi.getKeyState
