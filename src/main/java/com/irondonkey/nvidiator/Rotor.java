// Nvidiator Android: the rotor, the list of kinds a reader steps through to choose what "next"
// and "previous" move by.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
//
// NVDA changes what the arrow keys move by with its quick navigation keys: H for headings, K for
// links, and so on. A phone has no keyboard in reach, and TalkBack's answer to the same problem is
// the rotor: one gesture turns a dial of kinds, and the navigation gesture then moves by whichever
// kind the dial is on. This class holds the dial and its order, so the rule can be checked without
// a phone (tests/java). It is off by default: with no kind chosen, "next" and "previous" keep
// moving by item exactly as they did.
package com.irondonkey.nvidiator;

final class Rotor {
	private Rotor() {}

	/** No kind chosen: navigation stays as it was. */
	static final String OFF = "";

	/** The kinds, in the order the dial turns. The same names the quick navigation keys use, so
	 *  one matcher serves both. */
	static final String[] KINDS = {
		"heading", "link", "button", "edit", "checkbox", "combobox", "radio",
		"listitem", "graphic", "landmark", "formfield", "table"
	};

	private static final String[] NAMES = {
		"Headings", "Links", "Buttons", "Edit fields", "Check boxes", "Combo boxes", "Radio buttons",
		"List items", "Graphics", "Landmarks", "Form fields", "Tables"
	};

	/** What to say for a kind, and "Off" for none. An unknown kind is said as it is, so a saved
	 *  setting from a newer build is never swallowed. */
	static String name(String kind) {
		if (kind == null || kind.isEmpty()) return "Off";
		for (int i = 0; i < KINDS.length; i++) if (KINDS[i].equals(kind)) return NAMES[i];
		return kind;
	}

	/** True when this is a kind the dial knows. */
	static boolean isKind(String kind) {
		if (kind == null) return false;
		for (String k : KINDS) if (k.equals(kind)) return true;
		return false;
	}

	/** The next kind, wrapping past the last back to off. An unknown current value starts at the
	 *  first kind rather than staying stuck. */
	static String next(String current) {
		int i = indexOf(current);
		if (i < 0) return KINDS[0];
		return i + 1 >= KINDS.length ? OFF : KINDS[i + 1];
	}

	/** The previous kind, wrapping from off to the last. */
	static String previous(String current) {
		int i = indexOf(current);
		if (i < 0) return KINDS[KINDS.length - 1];
		return i == 0 ? OFF : KINDS[i - 1];
	}

	/** Position on the dial: -1 for off, 0..n-1 for a kind, and -2 for a value this build does not
	 *  know. */
	private static int indexOf(String kind) {
		if (kind == null || kind.isEmpty()) return -1;
		for (int i = 0; i < KINDS.length; i++) if (KINDS[i].equals(kind)) return i;
		return -2;
	}
}
