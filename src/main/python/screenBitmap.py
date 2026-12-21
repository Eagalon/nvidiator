# Nvidiator Android: NVDA screenBitmap module.
# Covered by the GNU General Public License, version 2.
import ctypes


class RGB(ctypes.Structure):
	_fields_ = [("red", ctypes.c_ubyte), ("green", ctypes.c_ubyte), ("blue", ctypes.c_ubyte)]


class ScreenBitmap:
	def __init__(self, width, height):
		self.width = width
		self.height = height

	def captureImage(self, x, y, w, h):
		return []


def rgbPixelBrightness(rgb):
	return int((0.299 * rgb.red) + (0.587 * rgb.green) + (0.114 * rgb.blue))
