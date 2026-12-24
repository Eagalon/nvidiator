// Nvidiator Android: plain-Java decisions for moving through items, kept free of Android classes
// so they can be tested on a computer (see tests/java).
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import java.util.HashSet;
import java.util.List;
import java.util.Set;

public final class FlowLogic {
    private FlowLogic() {}

    /** What Chromium and Firefox call the kind of item a letter key looks for. */
    static String htmlElement(String kind) {
        switch (kind) {
            case "edit": return "TEXT_FIELD";
            case "listitem": return "LIST_ITEM";
            case "formfield": return "CONTROL";
            case "heading": case "link": case "button": case "checkbox": case "combobox": case "radio":
            case "list": case "graphic": case "landmark": case "table":
                return kind.toUpperCase(java.util.Locale.ROOT);
            default: return null;
        }
    }

    /**
     * The app window a swipe goes on to past the edge of the current one. A tablet shows Settings
     * as two windows, the categories and the open page, and swipes have to reach both.
     *
     * @param tops the app windows' top edges, in the order the system lists them
     * @param lefts their left edges
     * @param cur the window the navigator is in, or -1
     * @param wrap whether the last window leads back to the first
     * @param rtl whether the screen reads right to left
     * @return the index of the window to go to, or -1 when there is none
     */
    public static int nextWindow(int[] tops, int[] lefts, int cur, int dir, boolean wrap, boolean rtl) {
        int n = tops.length;
        if (cur < 0 || n < 2) return -1;
        Integer[] order = new Integer[n];
        for (int i = 0; i < n; i++) order[i] = i;
        java.util.Arrays.sort(order, (a, b) -> tops[a] != tops[b] ? Integer.compare(tops[a], tops[b])
                : (rtl ? Integer.compare(lefts[b], lefts[a]) : Integer.compare(lefts[a], lefts[b])));
        int at = java.util.Arrays.asList(order).indexOf(cur) + dir;
        if (at >= 0 && at < n) return order[at];
        return wrap ? order[(at + n) % n] : -1;
    }

    /** Whether an unmodified Enter, Space, Up or Down belongs to browse mode, as in NVDA: Enter and
     *  Space press the item the navigator is on, because the browser's own focus is often somewhere
     *  else, and the arrows move through the page. */
    public static boolean browseKey(boolean modified, boolean web, boolean focusMode, boolean typing) {
        return !modified && web && !focusMode && !typing;
    }

    /**
     * Whether a swipe should scroll the list first. True when automatic scrolling is on, the
     * navigator is inside a list that can still scroll that way, and the next item in reading
     * order is outside that list (or there is none). That is the moment TalkBack users would
     * otherwise have to scroll with two fingers.
     */
    public static boolean shouldAutoScroll(boolean enabled, boolean insideScrollable, boolean canScrollThatWay,
                                           boolean nextIsInsideSameList) {
        return enabled && insideScrollable && canScrollThatWay && !nextIsInsideSameList;
    }

    /**
     * After a list scrolled, picks the item to move to.
     *
     * @param before the list's items before the scroll (each item's signature: text and type)
     * @param after the list's items after the scroll
     * @param navIndex where the navigator was in {@code before}, or -1
     * @param dir 1 for next, -1 for previous
     * @return the index in {@code after} to move to, or -1 when the scroll revealed nothing new
     */
    public static int pickAfterScroll(List<String> before, List<String> after, int navIndex, int dir) {
        if (after == null || after.isEmpty()) return -1;
        if (before == null) before = java.util.Collections.emptyList();
        String nav = navIndex >= 0 && navIndex < before.size() ? before.get(navIndex) : null;
        if (nav != null) {
            // Find the navigator's item in the new list. When several items look the same, use the one
            // whose neighbour (the item before it, for next; after it, for previous) also matches.
            int best = -1;
            int bestScore = -1;
            for (int j = 0; j < after.size(); j++) {
                if (!after.get(j).equals(nav)) continue;
                int score = 0;
                for (int k = 1; k <= 3; k++) {
                    int bi = navIndex - k * dir, ai = j - k * dir;
                    if (bi < 0 || ai < 0 || bi >= before.size() || ai >= after.size()) break;
                    if (before.get(bi).equals(after.get(ai))) score++; else break;
                }
                if (score > bestScore || (score == bestScore && dir > 0)) { best = j; bestScore = score; }
            }
            if (best >= 0) {
                int t = best + dir;
                if (t >= 0 && t < after.size()) return t;
                return -1;
            }
        }
        // The navigator's item scrolled away: take the first new item in the direction of travel.
        Set<String> old = new HashSet<>(before);
        if (dir > 0) {
            for (int j = 0; j < after.size(); j++) if (!old.contains(after.get(j))) return j;
        } else {
            for (int j = after.size() - 1; j >= 0; j--) if (!old.contains(after.get(j))) return j;
        }
        return -1;
    }
}
