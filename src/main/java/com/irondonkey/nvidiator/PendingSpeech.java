// Nvidiator Android: the phrases that arrive while the speech engine is coming back.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
//
// While the engine restarts, phrases were queued with no limit and no age, and every one of them
// was spoken the moment it came back: five seconds of navigation arrived at once, at the user, in
// one burst that said nothing about the gap. The rule now is that a phrase from before the restart
// is stale and dropped, the newest ones are spoken, and the user hears one phrase that speech is
// back rather than a pile of old ones.
//
// No Android types here, so the rule can be tested on a plain JVM (tests/java).
package com.irondonkey.nvidiator;

import java.util.ArrayList;
import java.util.List;

final class PendingSpeech {
	/** A phrase older than this when the engine returns is dropped, not spoken. */
	static final long STALE_MS = 1500;
	/** However fast phrases arrive, no more than this many are kept. */
	static final int MAX = 20;

	static final class Entry {
		final String text;
		final boolean interrupt;
		final long at;
		Entry(String text, boolean interrupt, long at) {
			this.text = text;
			this.interrupt = interrupt;
			this.at = at;
		}
	}

	/** What to speak when the engine comes back, and whether anything had to be dropped. */
	static final class Drain {
		final List<Entry> speak;
		final boolean dropped;
		Drain(List<Entry> speak, boolean dropped) {
			this.speak = speak;
			this.dropped = dropped;
		}
	}

	private final List<Entry> entries = new ArrayList<>();

	synchronized void add(String text, boolean interrupt, long now) {
		if (text == null || text.trim().isEmpty()) return;
		if (interrupt) entries.clear();
		entries.add(new Entry(text, interrupt, now));
		while (entries.size() > MAX) entries.remove(0);
	}

	/** Takes everything worth speaking at {@code now}: the stale phrases are gone, the rest are
	 *  returned oldest first and the queue is emptied. */
	synchronized Drain drain(long now) {
		List<Entry> speak = new ArrayList<>();
		boolean dropped = false;
		for (Entry e : entries) {
			if (now - e.at > STALE_MS) { dropped = true; continue; }
			speak.add(e);
		}
		entries.clear();
		return new Drain(speak, dropped);
	}

	synchronized void clear() { entries.clear(); }

	synchronized int size() { return entries.size(); }
}
