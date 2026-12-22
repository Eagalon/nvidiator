// Nvidiator Android: what the Python side may be asked to do while the service is going away.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
//
// shutdown() runs from onUnbind and onDestroy, which the system calls on the main thread while
// it is tearing the service down. Saving the configuration and stopping the add-ons are Python
// calls, and Python is often wedged when someone turns the reader off, so doing them inline can
// block the main thread for good: onDestroy never returns, and touch exploration stays on with
// no speech, which is the one state a blind user cannot get out of.
//
// So they are always posted to the Python thread, and the main thread waits for them only when
// Python is idle and there is something to wait for. When a call is already running the work is
// queued and the main thread leaves at once; when Python is frozen there is nothing to ask it.
//
// No Android types here, so the rule can be tested on a plain JVM (tests/java).
package com.irondonkey.nvidiator;

final class ShutdownPolicy {
	/** What to do with the Python work on the way out. */
	enum Action {
		/** Post it and leave: a call is already running, so waiting would wait for that. */
		POST,
		/** Post it and wait a short, bounded time: Python is idle, so this normally completes. */
		WAIT,
		/** Do not ask Python anything: it is frozen, so the call would never return. */
		SKIP,
	}

	/** How long the main thread may wait when Python is idle. Small on purpose. */
	static final long WAIT_MS = 250L;

	static Action decide(boolean pythonFrozen, boolean callInFlight) {
		if (pythonFrozen) return Action.SKIP;
		if (callInFlight) return Action.POST;
		return Action.WAIT;
	}
}
