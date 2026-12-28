// Nvidiator Android: reads Android's accessibility tree the way NVDA reads objects.
// Flattens AccessibilityNodeInfo into the JSON the Python side (androidRoles.py) understands,
// works out which nodes are worth stopping on (NVDA's simple review mode), and builds the
// container chain used for "list with 5 items" and "out of list".
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.os.Build;
import android.os.Bundle;
import android.text.Spanned;
import android.text.style.ClickableSpan;
import android.text.style.URLSpan;
import android.view.accessibility.AccessibilityNodeInfo;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

public final class Nodes {
    private Nodes() {}

    static String str(CharSequence cs) {
        return cs == null ? "" : cs.toString().trim();
    }

    static String simpleClass(AccessibilityNodeInfo n) {
        String c = str(n.getClassName());
        int i = Math.max(c.lastIndexOf('.'), c.lastIndexOf('$'));
        return i >= 0 ? c.substring(i + 1) : c;
    }

    static String extra(AccessibilityNodeInfo n, String key) {
        try {
            Bundle b = n.getExtras();
            if (b == null) return "";
            Object v = b.get(key);
            return v == null ? "" : v.toString();
        } catch (Exception e) {
            return "";
        }
    }

    static String chromeRole(AccessibilityNodeInfo n) {
        String r = extra(n, "AccessibilityNodeInfo.chromeRole");
        if (!r.isEmpty()) return r;
        Bundle b = n.getExtras();
        if (b == null || !b.containsKey("AccessibilityNodeInfo.geckoRole")) return "";
        return WebRole.fromGecko(extra(n, "AccessibilityNodeInfo.geckoRole"),
                !roleDescription(n).isEmpty(), !str(n.getContentDescription()).isEmpty());
    }
    /** How urgent a change here is: 0 not live, 1 polite, 2 assertive. Firefox reports the new text
     *  itself, and only the region around it is marked as live. */
    static int liveSetting(AccessibilityNodeInfo n) {
        int live = n.getLiveRegion();
        if (live != 0 || extra(n, "AccessibilityNodeInfo.geckoRole").isEmpty()) return live;
        AccessibilityNodeInfo p = n.getParent();
        for (int i = 0; i < 12 && p != null && live == 0; i++, p = p.getParent()) live = p.getLiveRegion();
        return live;
    }

    static String roleDescription(AccessibilityNodeInfo n) { return extra(n, "AccessibilityNodeInfo.roleDescription"); }

    static boolean isActionable(AccessibilityNodeInfo n) {
        if (n.isClickable() || n.isLongClickable() || n.isCheckable() || n.isEditable()) return true;
        if (n.isFocusable() && !isContainer(n)) return true;
        return Build.VERSION.SDK_INT >= 28 && n.isScreenReaderFocusable();
    }

    static boolean isContainer(AccessibilityNodeInfo n) {
        if (n.getChildCount() == 0) return false;
        if (n.getCollectionInfo() != null || n.isScrollable()) return true;
        String s = simpleClass(n);
        return s.endsWith("ScrollView") || s.equals("RecyclerView") || s.equals("ListView")
                || s.equals("GridView") || s.startsWith("ViewPager") || s.equals("WebView");
    }

    /** A web page's content, in any browser: Chromium and Firefox each mark their nodes. */
    static boolean isWeb(AccessibilityNodeInfo n) {
        return !chromeRole(n).isEmpty() || simpleClass(n).equals("WebView");
    }

    /** The page itself. */
    static boolean isWebRoot(AccessibilityNodeInfo n) {
        return simpleClass(n).equals("WebView") || chromeRoleNorm(n).equals("rootwebarea");
    }

    static boolean isWebWrapper(AccessibilityNodeInfo n) {
        return isWeb(n) && StopLogic.isWebWrapper(true, n.getChildCount(),
                !ownText(n).isEmpty() || !supplemental(n).isEmpty(), hasOwnWidget(n),
                // The outermost node of a Firefox page has the title as its text, and no role.
                simpleClass(n).equals("WebView") ? "rootwebarea" : chromeRoleNorm(n));
    }

    /** Chrome 150 and newer put a form field's label and the page's title here (Android 16). */
    static String supplemental(AccessibilityNodeInfo n) {
        return Build.VERSION.SDK_INT >= 36 ? str(n.getSupplementalDescription()) : "";
    }

    static String ownText(AccessibilityNodeInfo n) {
        String cd = str(n.getContentDescription());
        if (!cd.isEmpty()) return cd;
        return str(n.getText());
    }

    static boolean hasOwnWidget(AccessibilityNodeInfo n) {
        return n.isCheckable() || n.isEditable() || n.getRangeInfo() != null;
    }

    /** Text of non-actionable descendants, the way TalkBack and NVDA's simple review name a row.
     *  A leaf that only long-presses (chat message ticks like "sent", "delivered", "read") still
     *  speaks: its status is part of the row's meaning. */
    static String extraUiLabel(AccessibilityNodeInfo n) {
        if (Build.VERSION.SDK_INT >= 30) {
            String sd = str(n.getStateDescription());
            if (!sd.isEmpty()) return sd;
        }
        if (Build.VERSION.SDK_INT >= 28) {
            String tt = str(n.getTooltipText());
            if (!tt.isEmpty()) return tt;
        }
        // Without any name a button is skipped, and it can be the only way off the screen.
        if (n.isClickable() && n.getChildCount() == 0 && !isWeb(n)) return StopLogic.nameFromId(n.getViewIdResourceName());
        return "";
    }

    static void collectText(AccessibilityNodeInfo n, StringBuilder sb, int depth) {
        collectText(n, sb, depth, true);
    }

    private static void collectText(AccessibilityNodeInfo n, StringBuilder sb, int depth, boolean onlyVisible) {
        if (depth > 8) return;
        for (int i = 0; i < n.getChildCount(); i++) {
            AccessibilityNodeInfo c = n.getChild(i);
            if (c == null || (onlyVisible && !c.isVisibleToUser())) continue;
            if (isWebRoot(c)) {
                // The frame around a page is called by the page's title, not by all its text.
                String title = name(c);
                if (!title.isEmpty()) sb.append(sb.length() > 0 ? ", " : "").append(title);
                continue;
            }
            String status = tickWord(c);
            // Keep chat status tick icons even if their wrapper is clickable/focusable.
            if (status.isEmpty() && (c.isClickable() || c.isCheckable() || c.isEditable())) continue;
            String t = ownText(c);
            if (t.isEmpty()) t = extraUiLabel(c);
            if (!t.isEmpty()) {
                if (sb.length() > 0) sb.append(", ");
                sb.append(t);
                if (!status.isEmpty() && !t.toLowerCase(java.util.Locale.ROOT).contains(status)) {
                    sb.append(", ").append(status);
                }
                if (!str(c.getContentDescription()).isEmpty()) continue;
            } else if (!status.isEmpty()) {
                if (sb.length() > 0) sb.append(", ");
                sb.append(status);
            }
            collectText(c, sb, depth + 1, onlyVisible);
        }
    }

    /** Scan descendants for chat delivery/read/played ticks not already included in the parent label. */
    static void collectTicks(AccessibilityNodeInfo n, String baseLower, StringBuilder sb, int depth) {
        if (depth > 6) return;
        for (int i = 0; i < n.getChildCount(); i++) {
            AccessibilityNodeInfo c = n.getChild(i);
            if (c == null || !c.isVisibleToUser()) continue;
            String status = tickWord(c);
            if (!status.isEmpty() && !baseLower.contains(status)
                    && !sb.toString().toLowerCase(java.util.Locale.ROOT).contains(status)) {
                if (sb.length() > 0) sb.append(", ");
                sb.append(status);
            }
            collectTicks(c, baseLower, sb, depth + 1);
        }
    }

    /** A chat status icon as words: sent, delivered, read/seen, played, pending, failed.
     *  The rule itself lives in TickWord, which needs no Android types, so the JVM tests hold
     *  it: the description has to be the status, not merely contain it. */
    static String tickWord(AccessibilityNodeInfo n) {
        String d = str(n.getContentDescription());
        if (d.isEmpty() && Build.VERSION.SDK_INT >= 30) d = str(n.getStateDescription());
        if (d.isEmpty()) d = str(n.getText());
        return TickWord.from(d);
    }

    static String name(AccessibilityNodeInfo n) {
        String nm = nameWithoutCheck(n);
        AccessibilityNodeInfo check = nm.isEmpty() ? rowCheck(n, 0) : null;
        return check == null ? nm : ownText(check);
    }

    /** The check mark that is all a row consists of, as in Firefox's list of options: the row takes
     *  the click, and the mark inside holds the text and the state. */
    private static AccessibilityNodeInfo rowCheck(AccessibilityNodeInfo n, int depth) {
        if (depth == 0 && (!n.isClickable() || n.isCheckable() || n.isEditable())) return null;
        for (int i = 0; i < n.getChildCount() && depth < 3; i++) {
            AccessibilityNodeInfo c = n.getChild(i);
            if (c == null || c.isClickable()) continue;
            if (c.isCheckable() && !ownText(c).isEmpty()) return c;
            AccessibilityNodeInfo d = rowCheck(c, depth + 1);
            if (d != null) return d;
        }
        return null;
    }

    private static String nameWithoutCheck(AccessibilityNodeInfo n) {
        String t = ownText(n);
        // A page is called by its title, never by all the text on it.
        if (isWebRoot(n)) return t.isEmpty() ? supplemental(n) : t;
        if (!t.isEmpty() && !n.isEditable()) {
            if (n.getChildCount() > 0) {
                StringBuilder ticks = new StringBuilder();
                collectTicks(n, t.toLowerCase(java.util.Locale.ROOT), ticks, 0);
                if (ticks.length() > 0) return t + ", " + ticks;
            }
            return t;
        }
        if (n.isEditable()) return "";
        StringBuilder sb = new StringBuilder();
        String label = supplemental(n);
        if (label.isEmpty()) collectText(n, sb, 0);
        // A row half scrolled off the screen: its title is out of sight, but still its name.
        if (label.isEmpty() && sb.length() == 0) collectText(n, sb, 0, false);
        return StopLogic.pickName(t, label, sb.toString(), extraUiLabel(n));
    }

    static boolean hasSpeech(AccessibilityNodeInfo n) {
        if (!ownText(n).isEmpty() || !supplemental(n).isEmpty() || !extraUiLabel(n).isEmpty() || hasOwnWidget(n)) return true;
        if (Build.VERSION.SDK_INT >= 26 && !str(n.getHintText()).isEmpty()) return true;
        StringBuilder sb = new StringBuilder();
        collectText(n, sb, 0);
        return sb.length() > 0;
    }

    /** NVDA's simple review mode: the objects swipes stop on, in reading order. */
    // 2.5: ROOT CAUSE of the slow web navigation. Every single swipe rebuilt the whole list of
    // stops by walking the page tree node by node (each step is a call to the app that owns the
    // page), and the auto-scroll code then walked the tree again two or three more times per
    // swipe, also inside invisible parts of the page. Now the list is kept until the page really
    // changes (see invalidateStops, called from events) or for at most 1.5 seconds, and the walk
    // skips parts of the page that are not on screen.
    private static AccessibilityNodeInfo cacheRoot;
    private static List<AccessibilityNodeInfo> cacheStops;
    private static volatile long cacheGen = 0, cacheBuiltGen = -1;
    private static long cacheTime = 0;
    public static volatile int lastWalkCount = 0;
    static volatile long lastWalkMs = 0;
    /** Where the last list left out something above or below the window: the index of the stop after it. */
    private static java.util.Set<Integer> gapsAbove = new java.util.HashSet<>(), gapsBelow = new java.util.HashSet<>();

    /** Whether scrolling that way would show more between a stop of the last list and its neighbour.
     *  A bar fixed to the screen comes right after the visible text, but not after the whole text. */
    static boolean skipped(int from, int to, int dir) {
        return (dir > 0 ? gapsBelow : gapsAbove).contains(Math.max(from, to));
    }

    // 2.6: ROOT CAUSE of wrong clicks after the 2.5 caching. The kept list held the same node
    // objects for up to 1.5 seconds, "same root" was judged by node id only (not content), the
    // list was not dropped when our own focus changes hid a real page change, and nothing checked
    // a node before acting on it. A node that had moved or changed was still clicked.
    // Now: entries expire after 0.6 seconds, window, scroll and rotation changes clear the list,
    // and live() refreshes a node and compares it with what was recorded before any action.
    private static final long CACHE_MS = 1500;
    private static final java.util.IdentityHashMap<AccessibilityNodeInfo, String> sigs = new java.util.IdentityHashMap<>();

    public static void invalidateStops() {
        cacheGen++;
        synchronized (Nodes.class) {
            cacheStops = null;     // drop the old nodes at once (the system recycles them itself)
            cacheRoot = null;     // (recorded signatures stay: live() compares against them)
        }
    }

    private static String sigOf(AccessibilityNodeInfo n) {
        android.graphics.Rect r = new android.graphics.Rect();
        n.getBoundsInScreen(r);
        return str(n.getViewIdResourceName()) + "|" + str(n.getClassName()) + "|" + ownText(n) + "|" + r.flattenToString();
    }

    private static String sigNoBounds(String sig) {
        int i = sig.lastIndexOf('|');
        return i < 0 ? sig : sig.substring(0, i);
    }

    /** Returns a node that is safe to act on: refreshed, still visible, and still the same
     * thing that was recorded (text and place). A stale node is replaced by the same item found
     * again in a fresh list. Returns null when it is gone. */
    public static AccessibilityNodeInfo live(AccessibilityNodeInfo n) {
        if (n == null) return null;
        String expected;
        synchronized (Nodes.class) { expected = sigs.get(n); }
        boolean ok;
        try { ok = n.refresh(); } catch (Throwable t) { ok = false; }
        if (ok && n.isVisibleToUser()) {
            if (expected == null) return n;
            String curSig = sigOf(n);
            // A web node keeps its identity while its text changes ("Play" becomes "Pause").
            if (isWeb(n) || expected.equals(curSig) || sigNoBounds(expected).equals(sigNoBounds(curSig))) {
                synchronized (Nodes.class) { sigs.put(n, curSig); }
                return n;
            }
        }
        // Stale: rebuild the list and find the same item again.
        invalidateStops();
        NvidiatorService svc = NvidiatorService.get();
        // Its own window first: beside another pane, the active window is often the other one.
        android.view.accessibility.AccessibilityWindowInfo win = n.getWindow();
        AccessibilityNodeInfo root = win == null ? null : win.getRoot();
        if (root == null) root = svc == null ? null : svc.getRootInActiveWindow();
        if (root == null || expected == null) return ok && n.isVisibleToUser() ? n : null;
        String want = sigNoBounds(expected);
        List<AccessibilityNodeInfo> fresh = stops(root);
        List<String> found = new ArrayList<>();
        synchronized (Nodes.class) {
            for (AccessibilityNodeInfo c : fresh) {
                String cs = sigs.get(c);
                found.add(cs == null ? "" : sigNoBounds(cs));
            }
        }
        int at = StopLogic.onlyMatch(found, want);
        return at < 0 ? null : fresh.get(at);
    }

    /** The window root whose list is still good and holds this item, or null. Saves asking the
     *  system for the window again on every swipe. */
    static AccessibilityNodeInfo listedRoot(AccessibilityNodeInfo n) {
        synchronized (Nodes.class) {
            boolean good = n != null && cacheStops != null && cacheBuiltGen == cacheGen
                    && android.os.SystemClock.uptimeMillis() - cacheTime < CACHE_MS;
            return good && cacheStops.contains(n) ? cacheRoot : null;
        }
    }

    /** Whether an item says where it is in its list ("12 of 40"). Off is a setting: it is the one
     *  line that repeats on every item of a long list. Read when the node is described, so turning
     *  it off takes effect on the next item rather than at the next restart. */
    public static volatile boolean speakPosition = true;

    public static List<AccessibilityNodeInfo> stops(AccessibilityNodeInfo root) {
        if (root == null) return new ArrayList<>();
        long now = android.os.SystemClock.uptimeMillis();
        synchronized (Nodes.class) {
            if (cacheStops != null && cacheRoot != null && cacheRoot.equals(root) && cacheBuiltGen == cacheGen
                    && now - cacheTime < CACHE_MS) {
                return new ArrayList<>(cacheStops);
            }
        }
        List<AccessibilityNodeInfo> out = new ArrayList<>();
        long gen = cacheGen;
        gapsAbove = new java.util.HashSet<>();
        gapsBelow = new java.util.HashSet<>();
        android.graphics.Rect window = new android.graphics.Rect();
        root.getBoundsInScreen(window);
        collectStops(root, false, out, 0, window);
        lastWalkCount = out.size();
        lastWalkMs = android.os.SystemClock.uptimeMillis() - now;
        synchronized (Nodes.class) {
            cacheRoot = root;
            cacheStops = new ArrayList<>(out);
            cacheBuiltGen = gen;
            cacheTime = now;
            if (sigs.size() > 4000) sigs.clear();
            for (AccessibilityNodeInfo c : out) { try { sigs.put(c, sigOf(c)); } catch (Throwable ignored) {} }
        }
        return out;
    }

    /** A part of a page that is out of sight with everything in it: a long article took seconds to
     *  list without skipping these. A page's own box can be only one screen high and scroll away
     *  while its content is in sight, so the first and the last child have to agree. */
    private static int outOfWindow(AccessibilityNodeInfo n, android.graphics.Rect window) {
        int side = sideOfWindow(n, window), kids = n.getChildCount();
        for (int i = 0; side != 0 && i < kids; i += Math.max(1, kids - 1)) {
            AccessibilityNodeInfo c = n.getChild(i);
            if (c != null && sideOfWindow(c, window) != side) return 0;
        }
        return side;
    }

    private static int sideOfWindow(AccessibilityNodeInfo n, android.graphics.Rect window) {
        Bundle b = n.getExtras();
        if (b == null) return 0;
        if (b.containsKey("AccessibilityNodeInfo.unclippedTop")) {
            return StopLogic.sideOfWindow(b.getInt("AccessibilityNodeInfo.unclippedTop"),
                    b.getInt("AccessibilityNodeInfo.unclippedBottom"), window.top, window.bottom);
        }
        if (!b.containsKey("AccessibilityNodeInfo.geckoRole")) return 0;
        android.graphics.Rect r = new android.graphics.Rect();   // Firefox does not clip these
        n.getBoundsInScreen(r);
        return StopLogic.sideOfWindow(r.top, r.bottom, window.top, window.bottom);
    }

    private static void collectStops(AccessibilityNodeInfo n, boolean insideStop, List<AccessibilityNodeInfo> out, int depth,
            android.graphics.Rect window) {
        if (n == null || depth > 60 || out.size() > 3000) return;
        boolean visible = n.isVisibleToUser();
        if (!visible && depth > 0) {
            int side = outOfWindow(n, window);
            if (side != 0) { (side > 0 ? gapsBelow : gapsAbove).add(out.size()); return; }
        }
        boolean stop = false;
        if (visible) {
            boolean act = isActionable(n);
            if (act && !isContainer(n) && !isWebWrapper(n)) {
                stop = insideStop ? (hasOwnWidget(n) || !ownText(n).isEmpty() || hasSpeech(n)) : hasSpeech(n);
            } else if (!act && !insideStop && !ownText(n).isEmpty()) {
                stop = !isWeb(n) || !(isWebWrapper(n) || StopLogic.isBullet(ownText(n)));
            }
        }
        if (stop) out.add(n);
        // In Chrome/WebView, wrapper DOM containers frequently report isVisibleToUser()==false
        // even when their child headings, links, and paragraphs ARE visible on screen.
        // Only prune non-visible leaf/non-web nodes; always descend into web/container subtrees.
        boolean mayHoldVisibleWebChildren = (n.getChildCount() > 0)
                && (isContainer(n) || !chromeRoleNorm(n).isEmpty() || simpleClass(n).equals("WebView") || depth < 12);
        if (!visible && depth > 0 && !mayHoldVisibleWebChildren) return;
        boolean inside = StopLogic.swallowsChildren(insideStop, stop, stop && isContainer(n));
        for (int i = 0; i < n.getChildCount(); i++) {
            collectStops(n.getChild(i), inside, out, depth + 1, window);
        }
    }

    /** Finds what a finger on the screen means: the nearest actionable ancestor, or the text itself. */
    public static AccessibilityNodeInfo stopFor(AccessibilityNodeInfo n) {
        if (n == null) return null;
        AccessibilityNodeInfo cur = n;
        for (int i = 0; i < 8 && cur != null; i++) {
            if (cur.isVisibleToUser() && isActionable(cur) && !isContainer(cur) && !isWebWrapper(cur) && hasSpeech(cur)) return cur;
            cur = cur.getParent();
        }
        // A gap in a page belongs to the page or a section of it, which is not what the finger is on.
        if (!ownText(n).isEmpty() && !isWebWrapper(n)) return n;
        return null;
    }

    static boolean isReportableContainer(AccessibilityNodeInfo n) {
        String cr = Nodes.chromeRoleNorm(n);
        switch (cr) {
            case "list": case "listbox": case "table": case "grid": case "toolbar": case "tablist":
            case "navigation": case "banner": case "main": case "contentinfo": case "complementary":
            case "search": case "form": case "dialog": case "alertdialog": case "menu": case "menubar":
            case "tree": case "radiogroup": case "header": case "footer": case "landmark":
                return true;
            case "region": case "group": case "figure": case "iframe":
                return !containerName(n).isEmpty();   // without a name these say nothing useful
            default:
                break;
        }
        if (!cr.isEmpty()) return false;
        AccessibilityNodeInfo.CollectionInfo ci = n.getCollectionInfo();
        if (ci != null && (ci.getRowCount() > 1 || ci.getColumnCount() > 1)) return true;
        String s = simpleClass(n);
        return s.endsWith("Toolbar") || s.equals("TabLayout") || s.equals("TabWidget") || s.equals("RadioGroup")
                || s.equals("BottomNavigationView") || s.equals("NavigationBarView");
    }

    static String containerName(AccessibilityNodeInfo n) {
        String nm = str(n.getContentDescription());
        if (nm.isEmpty() && Build.VERSION.SDK_INT >= 28) nm = str(n.getPaneTitle());
        if (nm.isEmpty() && Build.VERSION.SDK_INT >= 34) nm = str(n.getContainerTitle());
        if (nm.isEmpty() && isWeb(n)) nm = str(n.getText());
        if (nm.isEmpty() && isWeb(n)) nm = supplemental(n);
        return nm;
    }

    /** A web drop-down: its name and the chosen option. Chromium sends the option as the text and
     *  the label apart; Firefox sends the label as the text and the option only as a child. */
    private static void putChoice(AccessibilityNodeInfo n, JSONObject o) throws org.json.JSONException {
        o.put("chromeRole", "comboboxselect");
        String own = ownText(n), label = supplemental(n), chosen = chosenOption(n, 0, false);
        // A closed list shows only the chosen option.
        if (chosen.isEmpty()) chosen = chosenOption(n, 0, true);
        AccessibilityNodeInfo by = label.isEmpty() ? n.getLabeledBy() : null;
        if (by != null) label = ownText(by);
        if (chosen.isEmpty() && !label.isEmpty()) chosen = own;
        if (!label.isEmpty()) o.put("name", label);
        if (!chosen.isEmpty() && !chosen.equals(o.optString("name"))) o.put("stateDesc", chosen);
    }

    private static String chosenOption(AccessibilityNodeInfo n, int depth, boolean shown) {
        for (int i = 0; i < n.getChildCount() && depth < 3; i++) {
            AccessibilityNodeInfo c = n.getChild(i);
            if (c == null) continue;
            if (shown ? c.isVisibleToUser() && chromeRoleNorm(c).equals("listboxoption") : c.isSelected()) return ownText(c);
            String s = chosenOption(c, depth + 1, shown);
            if (!s.isEmpty()) return s;
        }
        return "";
    }

    static String chromeRoleNorm(AccessibilityNodeInfo n) {
        String r = chromeRole(n);
        if (r.length() > 1 && r.charAt(0) == 'k' && Character.isUpperCase(r.charAt(1))) r = r.substring(1);
        return r.replace("_", "").replace("-", "").toLowerCase();
    }

    /** The containers around a node, outermost first. */
    public static List<AccessibilityNodeInfo> containers(AccessibilityNodeInfo n) {
        List<AccessibilityNodeInfo> out = new ArrayList<>();
        if (n == null) return out;
        AccessibilityNodeInfo p = n.getParent();
        int guard = 0;
        while (p != null && guard++ < 40) {
            if (isReportableContainer(p)) out.add(0, p);
            p = p.getParent();
        }
        return out;
    }

    static boolean hasLink(AccessibilityNodeInfo n) {
        CharSequence t = n.getText();
        if (t instanceof Spanned) {
            Spanned s = (Spanned) t;
            return s.getSpans(0, s.length(), URLSpan.class).length > 0
                    || (s.getSpans(0, s.length(), ClickableSpan.class).length > 0 && s.length() < 120);
        }
        return false;
    }

    static boolean hasAction(AccessibilityNodeInfo n, AccessibilityNodeInfo.AccessibilityAction a) {
        List<AccessibilityNodeInfo.AccessibilityAction> l = n.getActionList();
        return l != null && l.contains(a);
    }

    /** Document formatting settings (2.5): read live from the settings by the service. */
    public static volatile boolean reportTooltips = true, reportHeadings = true, reportLinks = true;

    public static JSONObject toJson(AccessibilityNodeInfo n) {
        JSONObject o = new JSONObject();
        try {
            o.put("cls", str(n.getClassName()));
            o.put("pkg", str(n.getPackageName()));
            String cr = chromeRole(n);
            if (!cr.isEmpty()) o.put("chromeRole", cr);
            String rd = roleDescription(n);
            if (!rd.isEmpty()) o.put("roleDesc", rd);
            o.put("name", name(n));
            String text = str(n.getText());
            if (!text.isEmpty()) o.put("text", text);
            if (n.isEditable()) {
                o.put("editable", true);
                String label = "";
                AccessibilityNodeInfo lb = n.getLabeledBy();
                if (lb != null) label = ownText(lb);
                if (label.isEmpty()) label = str(n.getContentDescription());
                if (label.isEmpty()) label = supplemental(n);
                if (!label.isEmpty()) o.put("label", label);
            }
            if (Build.VERSION.SDK_INT >= 26) {
                String hint = str(n.getHintText());
                if (!hint.isEmpty()) o.put("hint", hint);
                if (n.isShowingHintText()) o.put("showingHint", true);
            }
            if (n.isPassword()) o.put("password", true);
            if (n.isEditable() && n.isMultiLine()) o.put("multiLine", true);
            if (n.isCheckable()) {
                o.put("checkable", true);
                int checked = n.isChecked() ? 1 : 0;
                if (Build.VERSION.SDK_INT >= 36) {
                    try {
                        int c = n.getChecked();
                        checked = c == AccessibilityNodeInfo.CHECKED_STATE_PARTIAL ? 2 : (c == AccessibilityNodeInfo.CHECKED_STATE_TRUE ? 1 : 0);
                    } catch (Throwable ignored) {}
                }
                o.put("checked", checked);
            }
            AccessibilityNodeInfo check = nameWithoutCheck(n).isEmpty() ? rowCheck(n, 0) : null;
            if (check != null) {
                o.put("cls", str(check.getClassName()));
                o.put("checkable", true);
                o.put("checked", check.isChecked() ? 1 : 0);
            }
            if (n.isSelected()) o.put("selected", true);
            if (n.isClickable()) o.put("clickable", true);
            if (n.isLongClickable()) o.put("longClickable", true);
            if (n.isFocusable()) o.put("focusable", true);
            if (n.isFocused()) o.put("focused", true);
            o.put("enabled", n.isEnabled());
            try {
                android.graphics.Rect br = new android.graphics.Rect();
                n.getBoundsInScreen(br);
                if (!br.isEmpty()) {
                    org.json.JSONArray ba = new org.json.JSONArray();
                    ba.put(br.left);
                    ba.put(br.top);
                    ba.put(br.width());
                    ba.put(br.height());
                    o.put("bounds", ba);
                }
            } catch (Throwable ignored) {}
            android.view.accessibility.AccessibilityNodeInfo.CollectionItemInfo hii = n.getCollectionItemInfo();
            if (reportHeadings) {
                if (hii != null && hii.isHeading()) o.put("heading", true);
                else if (Build.VERSION.SDK_INT >= 28 && n.isHeading()) o.put("heading", true);
            }
            if (reportLinks && hasLink(n) && !n.isEditable()) o.put("link", true);
            AccessibilityNodeInfo.RangeInfo ri = n.getRangeInfo();
            if (ri != null) {
                JSONObject r = new JSONObject();
                r.put("min", ri.getMin());
                r.put("max", ri.getMax());
                r.put("cur", ri.getCurrent());
                r.put("type", ri.getType());
                o.put("range", r);
                boolean adj = hasAction(n, AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_FORWARD)
                        || hasAction(n, AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_BACKWARD)
                        || (Build.VERSION.SDK_INT >= 24 && hasAction(n, AccessibilityNodeInfo.AccessibilityAction.ACTION_SET_PROGRESS));
                if (adj) o.put("rangeAdjustable", true);
            }
            if (Build.VERSION.SDK_INT >= 30) {
                String sd = str(n.getStateDescription());
                if (!sd.isEmpty()) o.put("stateDesc", sd);
            }
            if (isWeb(n) && !n.isEditable() && (simpleClass(n).equals("Spinner") || chromeRoleNorm(n).startsWith("combobox"))) {
                putChoice(n, o);
            }
            if (Build.VERSION.SDK_INT >= 28) {
                String tip = str(n.getTooltipText());
                if (!tip.isEmpty() && reportTooltips) o.put("description", tip);
            }
            if (n.isContentInvalid()) {
                String err = str(n.getError());
                o.put("error", err.isEmpty() ? " " : err);
            }
            if (hasAction(n, AccessibilityNodeInfo.AccessibilityAction.ACTION_EXPAND)) o.put("expand", "collapsed");
            else if (hasAction(n, AccessibilityNodeInfo.AccessibilityAction.ACTION_COLLAPSE)) o.put("expand", "expanded");
            AccessibilityNodeInfo.CollectionItemInfo cii = n.getCollectionItemInfo();
            if (cii != null) {
                o.put("isListItem", true);
                AccessibilityNodeInfo parent = n.getParent();
                AccessibilityNodeInfo.CollectionInfo pci = null;
                for (int i = 0; i < 3 && parent != null && pci == null; i++) {
                    pci = parent.getCollectionInfo();
                    if (pci == null) parent = parent.getParent();
                }
                if (pci != null && speakPosition) {
                    int rows = pci.getRowCount(), cols = pci.getColumnCount();
                    if (cols <= 1 && rows > 0) {
                        o.put("posIndex", cii.getRowIndex() + 1);
                        o.put("posTotal", rows);
                    } else if (rows <= 1 && cols > 0) {
                        o.put("posIndex", cii.getColumnIndex() + 1);
                        o.put("posTotal", cols);
                    }
                    // A real table says where the cell is, in NVDA's words: "row 2 column 3".
                    int[] cell = CellPosition.forCell(rows, cols, cii.getRowIndex(), cii.getColumnIndex());
                    if (cell != null) {
                        o.put("rowNumber", cell[0]);
                        o.put("columnNumber", cell[1]);
                    }
                }
                if (cii.isSelected()) o.put("selected", true);
            }
            AccessibilityNodeInfo.CollectionInfo ci = n.getCollectionInfo();
            if (ci != null) {
                JSONObject c = new JSONObject();
                int rows = Math.max(ci.getRowCount(), 0), cols = Math.max(ci.getColumnCount(), 0);
                c.put("rows", rows);
                c.put("cols", cols);
                c.put("items", cols <= 1 ? rows : (rows <= 1 ? cols : rows * cols));
                o.put("collection", c);
            }
            if (Build.VERSION.SDK_INT >= 28) {
                String pane = str(n.getPaneTitle());
                if (!pane.isEmpty() && o.optString("name").isEmpty()) o.put("name", pane);
            }
        } catch (Exception ignored) {
        }
        return o;
    }

    /** Container JSON: only what is needed for "list with 5 items", not the descendants' text. */
    public static JSONObject containerJson(AccessibilityNodeInfo n) {
        JSONObject o = new JSONObject();
        try {
            o.put("cls", str(n.getClassName()));
            String cr = chromeRole(n);
            if (!cr.isEmpty()) o.put("chromeRole", cr);
            String rd = roleDescription(n);
            if (!rd.isEmpty()) o.put("roleDesc", rd);
            String nm = containerName(n);
            if (!nm.isEmpty()) o.put("name", nm);
            AccessibilityNodeInfo.CollectionInfo ci = n.getCollectionInfo();
            if (ci != null) {
                JSONObject c = new JSONObject();
                int rows = Math.max(ci.getRowCount(), 0), cols = Math.max(ci.getColumnCount(), 0);
                c.put("rows", rows);
                c.put("cols", cols);
                c.put("items", cols <= 1 ? rows : (rows <= 1 ? cols : rows * cols));
                o.put("collection", c);
            }
        } catch (Exception ignored) {
        }
        return o;
    }

    public static JSONArray containersJson(List<AccessibilityNodeInfo> list) {
        JSONArray a = new JSONArray();
        for (AccessibilityNodeInfo n : list) a.put(containerJson(n));
        return a;
    }

    /** Simple Java description, used only if Python has not started. */
    /** The role words the Java-only describer (core mode) speaks, keyed by the widget's
     *  own class. This runs before the first unlock, so its speech must still name the
     *  item the way NVDA does: role first where the name says nothing, states always. */
    private static String basicRole(AccessibilityNodeInfo n) {
        String cls = simpleClass(n);
        if (cls.contains("Switch")) return "switch";
        if (cls.contains("RadioButton")) return "radio button";
        if (cls.contains("ToggleButton")) return "toggle button";
        if (cls.contains("CheckBox")) return "checkbox";
        if (cls.contains("EditText") || cls.contains("AutoCompleteTextView") || n.isEditable()) return "edit";
        if (cls.contains("SeekBar")) return "slider";
        if (cls.contains("ProgressBar")) return "progress bar";
        if (cls.contains("Spinner")) return "combo box";
        if (cls.contains("ImageView") || cls.contains("ImageButton")) return n.isClickable() ? "button" : "graphic";
        if (cls.contains("Button")) return "button";
        if (cls.contains("TabWidget") || cls.contains("TabLayout") || cls.contains("Tab")) return "tab";
        if (cls.contains("ListView") || cls.contains("RecyclerView")) return "list";
        if (Build.VERSION.SDK_INT >= 28 && n.isHeading()) return "heading";
        return "";
    }

    public static String fallbackDescribe(AccessibilityNodeInfo n) {
        StringBuilder sb = new StringBuilder();
        boolean editable = n.isEditable();
        String text = str(n.getText());
        String desc = str(n.getContentDescription());
        String role = basicRole(n);
        String nm = editable && desc.length() > 0 ? desc : name(n);
        if (nm.isEmpty() && "graphic".equals(role)) nm = desc;
        if (!nm.isEmpty()) sb.append(nm);
        if (editable) {
            if (!role.isEmpty()) sb.append(", ").append(role);
            sb.append(", ").append(text.isEmpty() ? "blank" : text);
        } else if (!role.isEmpty()) {
            sb.append(", ").append(role);
        } else if (nm.isEmpty()) {
            if (!text.isEmpty()) sb.append(", ").append(text);
            else sb.append(", ").append(simpleClass(n));
        }
        if (n.isCheckable() && !role.contains("switch") && !role.contains("toggle")) {
            sb.append(n.isChecked() ? ", checked" : ", not checked");
        }
        if (role.contains("toggle") && n.isChecked()) sb.append(", pressed");
        if (n.isSelected()) sb.append(", selected");
        if (hasAction(n, AccessibilityNodeInfo.AccessibilityAction.ACTION_EXPAND)) sb.append(", collapsed");
        else if (hasAction(n, AccessibilityNodeInfo.AccessibilityAction.ACTION_COLLAPSE)) sb.append(", expanded");
        if (editable && n.isMultiLine()) sb.append(", multi line");
        if (hasLink(n) && !editable) sb.append(", link");
        if (n.isPassword()) sb.append(", protected");
        if (!n.isEnabled()) sb.append(", unavailable");
        android.view.accessibility.AccessibilityNodeInfo.RangeInfo ri = n.getRangeInfo();
        if (ri != null) {
            double span = ri.getMax() - ri.getMin();
            if (span > 0) {
                long pct = Math.round((ri.getCurrent() - ri.getMin()) * 100.0 / span);
                sb.append(", ").append(pct).append(" percent");
            }
        }
        return sb.toString().replaceAll("^, ", "").trim();
    }
}
