// Nvidiator Android: whether an add-on script may be dispatched to the script thread.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
//
// Add-on scripts run on their own thread, never on the main thread, so a script that loops
// cannot freeze the reader (a pure Python loop keeps answering the watchdog's ping, so the
// watchdog would never see it). The main thread waits a bounded time for the script's answer.
// When that wait times out the script is stuck: from then on gestures skip add-on scripts
// entirely rather than queueing behind one that will never finish, and the reader keeps
// working with its built-in commands. When the stuck script finally returns, scripts are
// allowed again.
//
// No Android types here, so the rule can be tested on a plain JVM (tests/java).
package com.irondonkey.nvidiator;

final class ScriptGate {
	/** What to do with a gesture that an add-on might handle. */
	enum Dispatch {
		/** Dispatch it and wait for the answer. */
		RUN,
		/** A previous script is stuck: do not dispatch, and do not wait. */
		SKIP_STUCK,
		/** A script is still running: do not queue behind it and do not wait for it. */
		SKIP_BUSY,
	}

	/** The longest a gesture ever waits for a script whose last answer was quick. */
	static final long FULL_WAIT_MS = 2000;
	/** The wait for a script whose last answer was slow: it gets a chance, not two seconds. */
	static final long SLOW_WAIT_MS = 250;
	/** An answer that took no longer than this counts as quick. */
	static final long QUICK_MS = 300;

	private boolean running;
	private boolean stuck;
	private long lastAnswerMs = -1;
	private long startedAt;

	/** Call before dispatching, at {@code now} on any monotonic clock. */
	synchronized Dispatch begin(long now) {
		if (stuck) return Dispatch.SKIP_STUCK;
		// A script that is still running gets no queue: the gesture would wait behind it, time
		// out, and mark a working add-on as stuck. It is skipped instead, and the reader's own
		// command runs.
		if (running) return Dispatch.SKIP_BUSY;
		running = true;
		startedAt = now;
		return Dispatch.RUN;
	}

	/** The script returned (or failed) at {@code now}: scripts are allowed again. Returns true
	 *  when scripts had been paused, which is when the user should hear that they are back. */
	synchronized boolean finished(long now) {
		running = false;
		lastAnswerMs = now - startedAt;
		boolean wasStuck = stuck;
		stuck = false;
		return wasStuck;
	}

	/** The wait timed out: treat the script as stuck until it returns. Returns true the first
	 *  time, which is when the user should be told that add-on commands are paused. */
	synchronized boolean timedOut() {
		if (stuck) return false;
		stuck = true;
		return true;
	}

	/** How long to wait for this gesture's answer. A script whose last answer was quick gets the
	 *  full wait; one that was already slow gets a short one, so a working but heavy add-on costs
	 *  the reader a quarter of a second instead of two. */
	synchronized long waitBudget() {
		if (lastAnswerMs < 0 || lastAnswerMs <= QUICK_MS) return FULL_WAIT_MS;
		return SLOW_WAIT_MS;
	}

	synchronized long lastAnswerMs() {
		return lastAnswerMs;
	}

	synchronized boolean isRunning() {
		return running;
	}

	synchronized boolean isStuck() {
		return stuck;
	}
}
