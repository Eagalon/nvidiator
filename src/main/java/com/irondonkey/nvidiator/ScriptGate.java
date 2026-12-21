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
	}

	private boolean running;
	private boolean stuck;

	/** Call before dispatching. */
	synchronized Dispatch begin() {
		if (stuck) return Dispatch.SKIP_STUCK;
		running = true;
		return Dispatch.RUN;
	}

	/** The script returned (or failed): scripts are allowed again. */
	synchronized void finished() {
		running = false;
		stuck = false;
	}

	/** The wait timed out: treat the script as stuck until it returns. */
	synchronized void timedOut() {
		stuck = true;
	}

	synchronized boolean isRunning() {
		return running;
	}

	synchronized boolean isStuck() {
		return stuck;
	}
}
