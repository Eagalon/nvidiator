# Nvidiator Android: NVDA 2025+ winBindings.shell32 compatibility.
# Covered by the GNU General Public License, version 2.
import ctypes
from shellapi import ShellExecute, ShellExecuteEx  # noqa: F401

dll = getattr(getattr(ctypes, "windll", None), "shell32", None)

def __getattr__(attr):
	global dll
	if dll is None:
		dll = getattr(getattr(ctypes, "windll", None), "shell32", None)
	if dll is not None and hasattr(dll, attr):
		return getattr(dll, attr)
	raise AttributeError(attr)
