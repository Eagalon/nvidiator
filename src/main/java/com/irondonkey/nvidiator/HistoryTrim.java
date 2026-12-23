// Nvidiator Android: what the speech history file keeps, and what it drops.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
//
// The history file was never trimmed: every phrase ever spoken was appended to it, the whole file
// was read at every start, and only the in-memory list was capped. On a phone that has been in use
// for months that is a slow start and a file nobody can open. The rule for what to keep is here,
// with no Android types, so the JVM tests hold it (tests/java).
package com.irondonkey.nvidiator;

import java.util.ArrayList;
import java.util.List;

final class HistoryTrim {
	private HistoryTrim() {}

	/** The lines worth keeping, oldest first: empty lines dropped, only the newest {@code max}. */
	static List<String> keepLast(List<String> all, int max) {
		List<String> kept = new ArrayList<>();
		if (all == null || max <= 0) return kept;
		for (String line : all) {
			if (line == null || line.isEmpty()) continue;
			kept.add(line);
		}
		if (kept.size() > max) kept = new ArrayList<>(kept.subList(kept.size() - max, kept.size()));
		return kept;
	}
}
