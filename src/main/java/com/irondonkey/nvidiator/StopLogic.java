// Nvidiator Android: plain-Java decisions about what an item is called and what swipes stop on,
// kept free of Android classes so tests/java can hold them.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import java.util.List;

final class StopLogic {
	private StopLogic() {}

	/** The words in a view's id: "app:id/btnCloseDialog" is "btn close dialog". */
	static String nameFromId(String id) {
		if (id == null || id.contains("obfuscated")) return "";   // Google's apps hide theirs
		return id.substring(id.lastIndexOf('/') + 1).replaceAll("([a-z])([A-Z])", "$1 $2")
				.replaceAll("[^\\p{L}\\p{N}]+", " ").trim().toLowerCase(java.util.Locale.ROOT);
	}

	/** An item's name. A state or a tooltip names it only when nothing else does: a Settings row
	 *  keeps its title in its children, and "Selected" must not replace it. */
	static String pickName(String own, String supplemental, String descendants, String extra) {
		if (!own.isEmpty()) return own;
		if (!supplemental.isEmpty()) return supplemental;
		return descendants.isEmpty() ? extra : descendants;
	}

	/** A web element that only holds others. Browsers report it as focusable or clickable when the
	 *  page gave it a tabindex or a click listener; stopping on it would swallow the text inside. */
	static boolean isWebWrapper(boolean web, int children, boolean ownText, boolean widget, String role) {
		if (!web || children == 0 || ownText || widget) return false;
		switch (role) {
			case "link": case "button": case "togglebutton": case "popupbutton": case "disclosuretriangle":
			case "menuitem": case "menuitemcheckbox": case "menuitemradio": case "tab": case "treeitem":
			case "option": case "listboxoption": case "menulistoption": case "combobox": case "comboboxselect":
			case "comboboxmenubutton": case "checkbox": case "radiobutton": case "switch": case "slider":
				return false;
			default:
				return true;
		}
	}

	/** Whether text below an item can still be a stop of its own. A list or a page never speaks
	 *  for what is inside it, even when it has a name. */
	static boolean swallowsChildren(boolean insideStop, boolean stop, boolean container) {
		return insideStop || (stop && !container);
	}

	/** The one signature equal to {@code want}, or -1 when none or several are: rows without text
	 *  of their own all look alike, and guessing moves to, or opens, the wrong one. */
	static int onlyMatch(List<String> signatures, String want) {
		int found = -1;
		for (int i = 0; i < signatures.size(); i++) {
			if (!want.equals(signatures.get(i))) continue;
			if (found >= 0) return -1;
			found = i;
		}
		return found;
	}
}
