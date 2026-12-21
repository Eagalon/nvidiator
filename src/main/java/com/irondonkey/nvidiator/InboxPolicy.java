// Nvidiator Android: what to do with an add-on package found in the NVDA folder.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
//
// Nothing that lands in /sdcard/NVDA/addons installs itself. An add-on is arbitrary Python and
// it would run inside this process, which holds an accessibility service, all files access, the
// clipboard and the microphone, so the user has to say yes: the folder route opens the same
// confirmation ("open with" does), with the same summary, version and permission list.
//
// The one thing that needs no question is a package already installed at that exact version,
// which is what is left in the folder after the user installed it from there. Asking again on
// every start would be noise.
//
// No Android types here, so the rule can be tested on a plain JVM (tests/java).
package com.irondonkey.nvidiator;

final class InboxPolicy {
	enum Decision {
		/** Show the install confirmation. */
		ASK,
		/** Already installed at this version: say nothing and leave the file alone. */
		ALREADY_INSTALLED,
	}

	private InboxPolicy() {}

	/**
	 * @param version the package's version, from its manifest
	 * @param installedVersion the installed version of the same add-on, or null when it is not installed
	 */
	static Decision decide(String version, String installedVersion) {
		if (version == null) version = "";
		if (installedVersion == null || installedVersion.isEmpty()) return Decision.ASK;
		if (!version.isEmpty() && version.equals(installedVersion)) return Decision.ALREADY_INSTALLED;
		return Decision.ASK;
	}
}
