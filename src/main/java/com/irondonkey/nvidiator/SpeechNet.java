// Nvidiator Android: the safety net that takes the reader away when it has no voice at all.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
//
// Deliberately free of Android types so the rules can be tested on a plain JVM (tests/java).
//
// Why the net exists: a reader whose service is on but which cannot speak is worse than no reader
// at all. It holds touch exploration, so the phone answers taps with silence. So when there is no
// voice, the reader takes itself off and the phone is usable again.
//
// Why it asks more than once: until 29 December 2026 it was a single look fifteen seconds after
// the service connected. A phone whose speech engine was still starting - just booted, mid-update,
// a cloud voice with no network yet - lost its reader at fifteen seconds and got no reader back
// until the person found the accessibility settings and turned it on again. Fifteen seconds is a
// guess about how long an engine takes, and a guess that turns a working reader off is the wrong
// way round: waiting costs a few seconds of a phone that is silent anyway, while turning off costs
// a blind person their reader.
//
// So the net now keeps asking. Three things end it:
//
// 1. A voice appears - the phone's engine answers, or the bundled voice is speaking (core mode) -
//    and the reader is left alone for good.
// 2. The engine answers that it cannot start. That is a verdict rather than a slow start, so the
//    reader is taken away at the same fifteen seconds as before.
// 3. Nothing has answered at all within a minute. That is an engine that is not coming, and the
//    reader is taken away then.
//
// The phone being locked is not one of them: the engine cannot start while the user data is still
// encrypted, so the countdown does not run there. It used to stop the net entirely, which meant a
// phone that was locked at fifteen seconds never had the net run at all.
package com.irondonkey.nvidiator;

final class SpeechNet {
	private SpeechNet() {}

	/** How long after the service connects the net first asks. */
	static final long FIRST_MS = 15000;

	/** How long an engine that has not answered at all is given before the reader is taken away. */
	static final long GIVE_UP_MS = 60000;

	/** How often the net asks again. */
	static final long STEP_MS = 2000;

	/** What the net says to do at this moment. */
	enum Step {
		/** There is a voice, or one is still coming: leave the reader alone. */
		WAIT,
		/** The phone is locked, so the engine cannot start yet: wait, and do not count this time. */
		WAIT_LOCKED,
		/** The engine answered that it cannot start: take the reader away. */
		OFF_NO_ENGINE,
		/** Nothing answered within the deadline: take the reader away. */
		OFF_TIMEOUT,
	}

	/**
	 * @param ready        the phone's speech engine has answered and can speak
	 * @param starting     an engine is being started and has not answered yet, either way
	 * @param failed       the engine answered that it cannot start
	 * @param locked       the phone is still locked, so its engine cannot start at all
	 * @param bundledVoice the reader is speaking through the bundled voice (core mode) with it working
	 * @param waitedMs     unlocked time since the net started counting
	 */
	static Step decide(boolean ready, boolean starting, boolean failed, boolean locked,
			boolean bundledVoice, long waitedMs) {
		if (ready) return Step.WAIT;
		// The bundled voice is a voice. A reader speaking through it is not a reader with no
		// speech, which is the only thing this net is for.
		if (bundledVoice) return Step.WAIT;
		if (locked) return Step.WAIT_LOCKED;
		// A start still in flight is not a failure: an engine that failed and is being tried
		// again (a chosen engine falling back to the phone's) gets its answer first.
		if (failed && !starting) return Step.OFF_NO_ENGINE;
		if (waitedMs < GIVE_UP_MS) return Step.WAIT;
		return Step.OFF_TIMEOUT;
	}
}
