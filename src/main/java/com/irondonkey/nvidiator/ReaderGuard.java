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
	 */
	static Step decide(boolean guardOn, boolean wanted, boolean hasService, boolean alreadyAlerted) {
		if (!guardOn || !wanted) return Step.QUIET;
		if (hasService) return Step.QUIET;
		if (alreadyAlerted) return Step.QUIET;
		return Step.ALERT;
	}
}
