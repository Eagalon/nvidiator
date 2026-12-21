# Nvidiator Android: stand-in for NVDA's globalVars module.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
# appDir points at the folder the Java side copies NVDA's locale data into
# (symbols.dic, characterDescriptions.dic and nvda.mo for each language), so NVDA's code
# finds it at appDir/locale/<lang>/ exactly as on Windows.
import os

appDir = os.environ.get("NVIDIATOR_APPDIR", os.path.dirname(os.path.abspath(__file__)))


class _AppArgs:
	"""globalVars.appArgs: NVDA's command-line options. Add-ons read configPath (where to keep
	their own files) most of all; the rest answer the "normal run" values."""

	secure = False
	launcher = False
	portablePath = None
	portable = False
	minimal = False
	disableAddons = False
	debugLogging = False
	noLogging = False
	noSounds = False
	quit = False
	easeOfAccess = False
	install = False
	installSilent = False
	createPortable = False
	createPortableSilent = False
	logLevel = 0
	logFileName = None
	language = "en"
	noSecureDesktop = False

	@property
	def configPath(self):
		import NVDAState

		return NVDAState.WritePaths.configDir

	def __getattr__(self, name):
		if name.startswith("__") and name.endswith("__"):
			raise AttributeError(name)
		return None


appArgs = _AppArgs()
speechDictionaryProcessing = True
