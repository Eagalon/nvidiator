// Nvidiator Android: where say all stops on a page that keeps loading more.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
//
// Say all scrolls a web page and reads on, which is what lets it read past the part Chrome has on
// the screen. On a feed that loads more as it scrolls there was no stopping point at all: the
// reading went on until the person stopped it, and nothing said it would ever stop (issue #21).
// The page cannot be the stopping point there, because a feed never stops growing. So the reading
// has a number, and the number is the app's own: the speech history keeps the newest 500 lines
// (SpeechHistory.MAX), so a reading that has gone past 500 items has outlived the record of what
// it said - the beginning of it is already gone from the history. That is where it stops.
//
// The rule carries no Android types, so the JVM tests hold it (tests/java).
package com.irondonkey.nvidiator;

final class SayAllLimit {
	private SayAllLimit() {}

	/** The most items one say all reads before it stops, whatever the page does. The same 500 as
	 *  the speech history keeps: past it, the reading is longer than the app's own record of it. */
	static final int MAX_STOPS = 500;

	/** How many of {@code wanted} items this part of the reading may speak, when {@code read} have
	 *  been spoken already. A part that comes out empty is not spoken at all. */
	static int allow(int read, int wanted) {
		if (wanted <= 0) return 0;
		int room = MAX_STOPS - Math.max(0, read);
		return room <= 0 ? 0 : Math.min(wanted, room);
	}

	/** Whether speaking {@code allowed} more items, after {@code read}, fills the reading to its
	 *  limit - the point where it must stop rather than scroll on. */
	static boolean atLimit(int read, int allowed) {
		return Math.max(0, read) + allowed >= MAX_STOPS;
	}
}
