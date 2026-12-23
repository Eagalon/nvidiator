// Nvidiator Android: the four-finger swipe up that hard reboots the reader.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
//
// Four swipes up within three seconds restart the Python core, which is the way out when the
// reader has stopped answering and nothing else on the phone can be reached. The counting lives
// here, away from the service, so it can be tested on a plain JVM: the gesture that carries it
// arrives through two different callbacks depending on the Android version, and the old code
// only counted it in the one the newer versions never call.
package com.irondonkey.nvidiator;

final class RestartGesture {
	/** How many swipes make a restart. */
	static final int SWIPES = 4;
	/** The swipes have to land within this many milliseconds of the first one. */
	static final long WINDOW_MS = 3000L;

	private final long[] times = new long[SWIPES];
	private int count;

	/** Records one four-finger swipe up at {@code nowMs}. True when it completes the restart. */
	synchronized boolean swipe(long nowMs) {
		times[count % SWIPES] = nowMs;
		count++;
		if (count < SWIPES) return false;
		long oldest = times[(count - SWIPES) % SWIPES];
		if (nowMs - oldest <= WINDOW_MS) {
			count = 0;
			return true;
		}
		// Too slow to count as one run of four: the oldest falls out of the window on the next
		// swipe, so a steady stream of swipes never triggers a restart by accident.
		return false;
	}

	/** How many swipes are in the current run, for the tests and the log. */
	synchronized int count() {
		return count;
	}

	synchronized void reset() {
		count = 0;
	}
}
