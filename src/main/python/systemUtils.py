# Nvidiator Android: real NVDA systemUtils module.
# Covered by the GNU General Public License, version 2.
import os
import globalVars


def openUserConfigurationDirectory():
	path = getattr(globalVars.appArgs, "configPath", "") or ""
	if path:
		try:
			from nvidiator import androidApi
			androidApi.openFile(path)
			return True
		except Exception:
			pass
	return False


def openDefaultConfigurationDirectory():
	return openUserConfigurationDirectory()


def getDesktopName():
	return "Default"


def hasUiAccess():
	return True


def openLayoutMessage():
	pass
