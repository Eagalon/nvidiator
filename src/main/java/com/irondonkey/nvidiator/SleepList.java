// Nvidiator Android: NVDA's sleep mode, per app, kept across restarts.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
//
// Sleep mode silences Nvidiator in one app: the list of apps the user put to sleep used to live
// only in memory, so turning the reader off and on again woke every app they had silenced, with
// no word about it. The list is now a preference like the games list, and this class holds the
// rule so it can be checked without a phone (tests/java).
package com.irondonkey.nvidiator;

import java.util.LinkedHashSet;
import java.util.Set;

final class SleepList {
	private SleepList() {}

	/** A new list with {@code pkg} added when it was not in it, and removed when it was. The
	 *  caller's set is left alone, so a failed save cannot half-change what is on screen. */
	static Set<String> withToggled(Set<String> current, String pkg) {
		Set<String> next = new LinkedHashSet<>();
		if (current != null) next.addAll(current);
		if (pkg == null || pkg.isEmpty()) return next;
		if (!next.remove(pkg)) next.add(pkg);
		return next;
	}

	/** True when Nvidiator should stay quiet in this app. An empty list sleeps nowhere. */
	static boolean sleepsIn(Set<String> list, String pkg) {
		if (list == null || list.isEmpty() || pkg == null || pkg.isEmpty()) return false;
		return list.contains(pkg);
	}
}
