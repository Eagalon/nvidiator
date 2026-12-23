// Nvidiator Android: when to restart a speech engine that has stopped answering.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
//
// Deliberately free of Android types so the decision can be tested on a plain JVM
// (tests/java). Speech.java owns the engine; this owns the judgement about it.
//
// The rule: one failed utterance is a bad phrase, two inside a minute is a dead engine. A dead
// engine is restarted at most once a minute, so a broken engine cannot be restarted in a loop.
// If the restart does not bring it back, the user is told once, with the voice that does not
// depend on it, and then nothing more is said about it.
package com.irondonkey.nvidiator;

final class SpeechWatch {
	/** What the caller should do after a failure. */
	enum Action {
		/** Not enough evidence yet, or already tried recently. Say nothing. */
		NONE,
		/** The engine looks dead: restart it. */
		RESTART,
		/** The restart did not work: tell the user once. */
		GIVE_UP,
	}

	/** Two failures closer together than this are one dead engine. */
	static final long WINDOW_MS = 60_000;
	/** How many failures inside the window before the engine is treated as dead. */
	static final int FAILURES_BEFORE_RESTART = 2;
	/** Never restart more often than this. */
	static final long RESTART_COOLDOWN_MS = 60_000;

	private int failures;
	private long lastFailureAt = -1;
	private long lastRestartAt = -1;
	private boolean toldUser;

	/** Records one failed utterance at time {@code now} (ms, any monotonic clock). */
	synchronized Action failure(long now) {
		if (lastFailureAt >= 0 && now - lastFailureAt > WINDOW_MS) {
			// The last failure is old: this is a new problem, not a continuing one.
			failures = 0;
		}
		lastFailureAt = now;
		failures++;
		if (failures < FAILURES_BEFORE_RESTART) return Action.NONE;
		if (lastRestartAt >= 0 && now - lastRestartAt < RESTART_COOLDOWN_MS) return Action.NONE;
		lastRestartAt = now;
		failures = 0;
		return Action.RESTART;
	}

	/** The engine answered: forget the failures, and allow a future warning again. */
	synchronized void healthy() {
		failures = 0;
		toldUser = false;
	}

	/** The restart did not bring the engine back. Told once, then never again. */
	synchronized Action gaveUp() {
		if (toldUser) return Action.NONE;
		toldUser = true;
		return Action.GIVE_UP;
	}

	/** Test seam: how many failures are counted against the engine right now. */
	synchronized int failures() {
		return failures;
	}
}
