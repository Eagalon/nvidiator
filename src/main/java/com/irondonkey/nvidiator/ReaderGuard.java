// Nvidiator Android: whether to tell the person that the reader has been switched off.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
//
// Deliberately free of Android types so the rules can be tested on a plain JVM (tests/java).
//
// Why this exists: the platform sometimes takes the reader away on its own. On 29 December 2026 it
// did it inside a check with the app's process alive and the service gone from the platform's list,
// and the person in that state has no speech and no way to read a message about it. A person who
// switches the reader off themselves is in the same silent state on purpose, and must never be told
// to turn it back on - so the app has to know which of the two happened, and that is what this
// decides.
//
// The state it needs is three facts:
//
// - wanted: the reader is meant to be on. Set when the accessibility service connects, cleared
//   whenever the app turns the reader off on purpose - the menu's Exit, the volume-key exit, a
//   switch to TalkBack, or the speech safety net deciding there is no voice.
// - hasService: the platform still lists this app's accessibility service as enabled.
// - guardOn: the person has not turned the notice off. Somebody who switches the reader on and off
//   all day does not want a notification every time, and it is their phone.
//
// Only "wanted, guard on, and the platform no longer has it" is worth a word. Everything else is
// quiet, including the case that matters most: the person turned it off and knows.
//
// One case needs a fourth fact. A person who turns the reader off in the system's own Accessibility
// screen is standing in front of the switch, and telling them about it afterwards is noise. The
// accessibility service saw which window was in front a moment before it went, so if that was a
// system Settings screen the app stays quiet and says in the log that it did. The app cannot ask
// the platform afterwards: the query needs a special permission we do not hold and will not ask
// for, and the service that could have answered is the thing that just went.
package com.irondonkey.nvidiator;

final class ReaderGuard {
	private ReaderGuard() {}

	/** What the guard says to do at this moment. */
	enum Step {
		/** Nothing to say: the reader is on, is not wanted, or the person turned the notice off. */
		QUIET,
		/** The reader was on and the platform no longer has it: say so, once. */
		ALERT,
	}

	/**
	 * @param guardOn        the notice is switched on in settings
	 * @param wanted         the reader is meant to be on, and nobody in the app turned it off
	 * @param hasService     the platform still lists this app's accessibility service as enabled
	 * @param alreadyAlerted this same disappearance has already been reported
	 * @param inSettings     the last window the service saw was the system Settings screen, so the
	 *                       person is most likely the one who turned it off
	 */
	static Step decide(boolean guardOn, boolean wanted, boolean hasService, boolean alreadyAlerted,
			boolean inSettings) {
		if (!guardOn || !wanted) return Step.QUIET;
		if (hasService) return Step.QUIET;
		if (inSettings) return Step.QUIET;
		if (alreadyAlerted) return Step.QUIET;
		return Step.ALERT;
	}

	/**
	 * Whether a package is the system's own Settings app. Named by pattern and proved to be a
	 * system app, rather than by a list of package names: the name differs between vendors and a
	 * list would be wrong on the first phone it did not know.
	 */
	static boolean looksLikeSystemSettings(String pkg, boolean systemApp) {
		if (pkg == null || pkg.isEmpty() || !systemApp) return false;
		if (pkg.equals("com.android.settings")) return true;
		return pkg.endsWith(".settings");
	}
}
