# Nvidiator Android: NVDA's vision layer, for real. Vision providers enhance what the
# screen shows (magnifier, cursor highlights, screen curtain). On Android the screen is
# owned by the apps, so this port runs providers whose visual effects are honest no-ops
# BUT whose lifecycle is real: providers register, start, stop and are queried exactly
# as NVDA's vision API does, so vision-based add-ons load and run.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Covered by the GNU General Public License, version 2.

import extensionPoints


class VisionProviderBase(object):
	"""Base class every vision provider derives from."""

	def __init__(self, **kwargs):
		super().__init__(**kwargs)

	def terminate(self):
		"""The provider is being unloaded: clear timers and state here."""
		pass

	def registerEventExtensionPoints(self, extensionPoints):
		"""Providers hook screen changes here; the Android port passes an empty namespace
		object so subclasses that override it run."""
		pass


class _Handler:
	"""NVDA's vision handler: the provider registry, with real start/stop."""

	def __init__(self):
		self.providers = []          # active provider instances
		self._registeredClasses = [] # provider classes registered by add-ons

	def getProviderClass(self, name):
		"""The registered provider class with this module name."""
		for cls in self._registeredClasses:
			if getattr(cls, "__module__", "").endswith(name) or getattr(cls, "__name__", "") == name:
				return cls
		return None

	def registerProvider(self, cls):
		"""Registers (and starts) a provider class. Starting is real: the instance is
		created, its extension-point hooks are called, and terminate() runs on unload."""
		if cls not in self._registeredClasses:
			self._registeredClasses.append(cls)
		instance = cls()
		try:
			instance.registerEventExtensionPoints(extensionPoints)
		except Exception:
			pass
		self.providers.append(instance)
		return instance

	def unregisterProvider(self, cls):
		for inst in list(self.providers):
			if isinstance(inst, cls):
				try:
					inst.terminate()
				except Exception:
					pass
				self.providers.remove(inst)
		if cls in self._registeredClasses:
			self._registeredClasses.remove(cls)

	def terminate(self):
		for inst in list(self.providers):
			try:
				inst.terminate()
			except Exception:
				pass
		self.providers = []


handler = _Handler()


def initialize():
	"""Called once at startup. Core providers (screen curtain, magnifier) do not exist
	on a phone, so nothing is started here - the registry is ready for add-ons."""
	pass


def terminate():
	handler.terminate()


def registerProvider(cls):
	return handler.registerProvider(cls)


def unregisterProvider(cls):
	return handler.unregisterProvider(cls)


def getProviderClass(name):
	return handler.getProviderClass(name)
