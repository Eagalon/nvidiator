# Nvidiator Android: stand-in for NVDA's NVDAState module.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
import os


class _WritePaths:
	class _LazyConfigDir:
		"""The config folder, evaluated on every read: HOME is finalised before add-ons
		load, and a value frozen at import time can point at a folder that cannot exist."""
		def __get__(self, obj, cls):
			path = os.path.join(os.environ.get("HOME", "/tmp"), "nvidiator-config")
			try:
				# Add-ons write files straight into this folder, so it has to exist.
				os.makedirs(path, exist_ok=True)
			except OSError:
				pass
			return path

	configDir = _LazyConfigDir()

	def _sub(self, *names) -> str:
		path = os.path.join(self.configDir, *names)
		try:
			os.makedirs(path, exist_ok=True)
		except OSError:
			pass
		return path

	@property
	def addonsDir(self) -> str:
		return self._sub("addons")

	@property
	def scratchDir(self) -> str:
		return self._sub("scratch")

	@property
	def updatesDir(self) -> str:
		return self._sub("updates")

	@property
	def profilesDir(self) -> str:
		return self._sub("profiles")

	@property
	def nvdaConfigFile(self) -> str:
		return os.path.join(self.configDir, "nvda.ini")

	@property
	def speechDictsDir(self) -> str:
		"""The folder the user's speech dictionaries live in (default.dic, emoticons.dic
		and friends); add-ons read and write their dictionaries here."""
		return os.path.join(self.configDir, "speechDicts")

	@property
	def addonsDataDir(self) -> str:
		"""Per-add-on data a bundle may keep outside its own installed folder."""
		return os.path.join(self.configDir, "addonsData")

	@property
	def addonsStateDir(self) -> str:
		"""Where an add-on's saved state (positions, counters) is kept."""
		return os.path.join(self.addonsDataDir, "state")

	def getSymbolsConfigFile(self, locale: str) -> str:
		return os.path.join(self.configDir, f"symbols-{locale}.dic")


WritePaths = _WritePaths()


def shouldWriteToDisk() -> bool:
	# User symbol editing is not ported yet, so nothing is written.
	return False
