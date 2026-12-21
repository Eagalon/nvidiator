# Nvidiator Android: stand-in for NVDA's versionInfo module (the old name of buildVersion).
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
from buildVersion import *  # noqa: F401,F403
from buildVersion import (  # noqa: F401
	name, longName, publisher, copyright, url, version_year, version_major, version_minor, version_build,
	version, version_detailed, isTestVersion, isRelease, updateVersionType, pre_release,
)

version_year_major = (version_year, version_major)
