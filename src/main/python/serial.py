# Nvidiator Android: pyserial compatibility module.
# Covered by the GNU General Public License, version 2.
class SerialException(OSError):
	pass


class Serial:
	def __init__(self, *args, **kwargs):
		self.is_open = False

	def close(self):
		self.is_open = False
