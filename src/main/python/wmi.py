# Nvidiator Android: wmi compatibility module.
# Covered by the GNU General Public License, version 2.
class WMI:
	def __init__(self, *args, **kwargs):
		pass

	def __getattr__(self, name):
		if name.startswith("__"):
			raise AttributeError(name)
		return lambda *a, **kw: []
