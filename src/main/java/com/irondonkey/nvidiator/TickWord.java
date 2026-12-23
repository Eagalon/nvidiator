// Nvidiator Android: the words for a chat status icon (sent, delivered, read, played...).
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
//
// The status used to be found by asking whether the icon's description contained the word, so
// "consent" was reported as "sent" and a label saying "already read" was reported as a tick the
// message does not have. Telling a blind user a message was read when it was not is the kind of
// mistake they cannot check for themselves, so the match is exact now: the description has to be
// the status, not merely contain it.
//
// The cost is the other way round: an app that describes the icon as "Message delivered" is no
// longer reported. A missing word is quieter than a wrong one, and the description can be widened
// here the day such an app is found.
//
// No Android types here, so the rule can be tested on a plain JVM (tests/java).
package com.irondonkey.nvidiator;

import java.util.Locale;

final class TickWord {
	private TickWord() {}

	/** The status an icon's description names, or "" when it names none. */
	static String from(String description) {
		String d = normalise(description);
		if (d.isEmpty()) return "";
		if (d.equals("not sent") || d.equals("failed")) return "not sent";
		if (d.equals("played") || d.equals("listened")) return "played";
		if (d.equals("read") || d.equals("seen") || d.equals("blue check") || d.equals("blue tick")) return "read";
		if (d.equals("delivered") || d.equals("double check") || d.equals("double tick")) return "delivered";
		if (d.equals("sent") || d.equals("single check") || d.equals("single tick")) return "sent";
		if (d.equals("pending") || d.equals("sending") || d.equals("waiting")) return "pending";
		return "";
	}

	/** Lower case, trimmed, with the punctuation an icon description often carries removed. */
	static String normalise(String s) {
		if (s == null) return "";
		String d = s.toLowerCase(Locale.ROOT).trim();
		while (d.endsWith(".") || d.endsWith(",") || d.endsWith("!") || d.endsWith(":")) {
			d = d.substring(0, d.length() - 1).trim();
		}
		return d;
	}
}
