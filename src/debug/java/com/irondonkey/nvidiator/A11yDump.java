// Nvidiator Android: the active window's accessibility tree, as text, for the device checks.
//
// The emulator's own uiautomator dump reported this app's nodes and none of their descriptions -
// thirteen nodes, zero described, on a screen full of buttons and spinners that a screen reader
// reads perfectly well. So the checks read the tree the way the reader does: from the app's own
// accessibility service, getRootInActiveWindow(), which is the same AccessibilityNodeInfo the
// platform hands to a screen reader. This class only turns that tree into lines a shell can grep.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.view.accessibility.AccessibilityNodeInfo;

final class A11yDump {
    /** The tag the device checks read the dump under. */
    static final String TAG = "NvidiatorA11y";

    private A11yDump() {
    }

    /**
     * One line per node, breadth first by depth: class, text, content description, checked state and
     * where it sits on the screen, so a check can both read the words and tap the thing.
     *
     * @param root the active window's root, or null when nothing is active
     * @param max  the most nodes to describe, so a deep screen cannot flood the log
     */
    static String capture(AccessibilityNodeInfo root, int max) {
        if (root == null) return "A11Y: no active window";
        StringBuilder out = new StringBuilder();
        int[] count = {0, 0};
        walk(root, out, count, max, 0);
        return "A11Y: " + count[0] + " nodes, " + count[1] + " described\n" + out;
    }

    private static void walk(AccessibilityNodeInfo n, StringBuilder out, int[] count, int max,
                             int depth) {
        if (n == null || count[0] >= max || depth > 40) return;
        count[0]++;
        String text = n.getText() == null ? "" : n.getText().toString();
        String desc = n.getContentDescription() == null ? "" : n.getContentDescription().toString();
        if (!desc.isEmpty()) count[1]++;
        String cls = n.getClassName() == null ? "?" : n.getClassName().toString();
        cls = cls.substring(cls.lastIndexOf('.') + 1);
        String checked = n.isCheckable() ? (n.isChecked() ? "true" : "false") : "-";
        String at = "";
        android.graphics.Rect r = new android.graphics.Rect();
        n.getBoundsInScreen(r);
        if (r.width() > 0 && r.height() > 0) {
            at = " at=" + ((r.left + r.right) / 2) + "," + ((r.top + r.bottom) / 2);
        }
        out.append("A11Y node ").append(count[0])
                .append(" d").append(depth).append(' ').append(cls)
                .append(" text=\"").append(oneLine(text)).append('"')
                .append(" desc=\"").append(oneLine(desc)).append('"')
                .append(" checked=").append(checked)
                .append(at)
                .append('\n');
        for (int i = 0; i < n.getChildCount(); i++) {
            walk(n.getChild(i), out, count, max, depth + 1);
        }
    }

    /** A description with a newline in it would split one node across two log lines. */
    private static String oneLine(String s) {
        return s.replace('\n', ' ').replace('\r', ' ');
    }
}
