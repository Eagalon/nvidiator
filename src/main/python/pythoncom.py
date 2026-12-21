# Nvidiator Android: pythoncom compatibility module.
# Covered by the GNU General Public License, version 2.
import pywintypes

com_error = pywintypes.com_error
COINIT_APARTMENTTHREADED = 0x2
COINIT_MULTITHREADED = 0x0


def CoInitialize():
	pass


def CoInitializeEx(flags=0):
	pass


def CoUninitialize():
	pass


def PumpWaitingMessages():
	return 0
