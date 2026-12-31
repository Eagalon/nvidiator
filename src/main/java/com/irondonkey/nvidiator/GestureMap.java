// Nvidiator Android: touch gesture bindings, with the user's own changes from Input gestures.
// Plain Java (no Android classes) so it can be tested on a computer.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public final class GestureMap {
    private GestureMap() {}

    /** The command id for "do nothing"; a gesture bound to it is left to Android. */
    public static final String NONE = "none";

    /** Every gesture Nvidiator can bind, in the order Input gestures lists them, with its spoken name. */
    public static final String[][] GESTURES = {
            {"swipeRight", "Swipe right"},
            {"swipeLeft", "Swipe left"},
            {"swipeUp", "Swipe up"},
            {"swipeDown", "Swipe down"},
            {"swipeLeftRight", "Swipe left then right"},
            {"swipeRightLeft", "Swipe right then left"},
            {"swipeUpDown", "Swipe up then down"},
            {"swipeDownUp", "Swipe down then up"},
            {"swipeDownRight", "Swipe down then right"},
            {"swipeDownLeft", "Swipe down then left"},
            {"swipeUpLeft", "Swipe up then left"},
            {"swipeUpRight", "Swipe up then right"},
            {"swipeLeftUp", "swipe left then up"},
            {"swipeLeftDown", "swipe left then down"},
            {"swipeRightUp", "swipe right then up"},
            {"swipeRightDown", "swipe right then down"},
            {"2fingerTap", "Two-finger tap"},
            {"2fingerDoubleTap", "Two-finger double tap"},
            {"2fingerTripleTap", "2 finger triple tap"},
            {"2fingerDoubleTapHold", "2 finger double tap and hold"},
            {"3fingerTap", "Three-finger tap"},
            {"3fingerDoubleTap", "3 finger double tap"},
            {"3fingerTripleTap", "3 finger triple tap"},
            {"3fingerDoubleTapHold", "3 finger double tap and hold"},
            {"3fingerSwipeUp", "3 finger swipe up"},
            {"3fingerSwipeDown", "3 finger swipe down"},
            {"3fingerSwipeLeft", "3 finger swipe left"},
            {"3fingerSwipeRight", "3 finger swipe right"},
            {"4fingerTap", "4 finger tap"},
            {"4fingerDoubleTap", "4 finger double tap"},
            {"4fingerTripleTap", "4 finger triple tap"},
            {"4fingerSwipeUp", "Four-finger swipe up"},
            {"4fingerSwipeDown", "4 finger swipe down"},
            {"4fingerSwipeLeft", "4 finger swipe left"},
            {"4fingerSwipeRight", "4 finger swipe right"},
    };

    /** Every command a gesture can run, in the order Input gestures offers them. */
    public static final String[] COMMANDS = {
            "next", "previous", "up", "down", "objNext", "objPrevious", "objParent", "objChild",
            "activate", "nodeActions", "current", "focus", "title", "readWindow",
            "sayAll", "stop", "nextWord", "previousWord", "spell", "clipboard", "copyLastPhrase", "historyPrevious", "historyNext", "sleepMode", "touchMode", "ringNext", "ringPrevious",
            "ringUp", "ringDown", "clearEdit", "paste", "copy", "cut", "selectAll", "scrollForward",
            "scrollBackward", "autoScroll", "tapInterrupt", "menu", "settings", "inputGestures", "addonStore",
            "console", "speechViewer", "speechMode", "passThrough", "symbolLevel", "typedChars", "typedWords", "sayCap",
            "time", "date", "fasterSpeech", "slowerSpeech", "battery", "healthScan", "inputHelp", "back", "home", "recents", "notifications", "quickSettings",
            "top", "bottom", "focusNavBar", "focusStatusBar", "addGame", "quit", "rotorNext", "rotorPrevious", NONE,
    };

    /** Nvidiator's own bindings, before the user changes anything. */
    public static final Map<String, String> DEFAULTS = new LinkedHashMap<>();
    static {
        DEFAULTS.put("swipeRight", "next");
        DEFAULTS.put("swipeLeft", "previous");
        DEFAULTS.put("swipeUp", "up");
        DEFAULTS.put("swipeDown", "down");
        DEFAULTS.put("swipeLeftRight", "clearEdit");   // v0.2: clears the edit box; elsewhere reports the current item
        DEFAULTS.put("swipeRightLeft", "paste");       // v0.2: pastes; elsewhere moves to the focus
        DEFAULTS.put("swipeUpDown", "nodeActions");
        DEFAULTS.put("swipeDownUp", "sayAll");
        DEFAULTS.put("swipeDownRight", "menu");        // TalkBack's menu gesture opens the NVDA menu
        DEFAULTS.put("swipeDownLeft", "back");
        DEFAULTS.put("swipeUpLeft", "home");
        DEFAULTS.put("swipeUpRight", "speechViewer");
        DEFAULTS.put("swipeLeftUp", "recents");
        DEFAULTS.put("swipeLeftDown", "title");
        DEFAULTS.put("swipeRightUp", "time");
        DEFAULTS.put("swipeRightDown", "notifications");
        DEFAULTS.put("2fingerTap", "stop");
        DEFAULTS.put("2fingerDoubleTap", "menu");     // NVDA's ts:2finger_double_tap
        DEFAULTS.put("2fingerTripleTap", "symbolLevel");
        DEFAULTS.put("3fingerTap", "menu");           // TalkBack's menu gesture
        DEFAULTS.put("3fingerDoubleTap", "touchMode"); // NVDA's ts:3finger_tap
        DEFAULTS.put("3fingerTripleTap", "speechMode");
        DEFAULTS.put("3fingerSwipeDown", "scrollForward");  // page scroll (TalkBack uses two
        DEFAULTS.put("3fingerSwipeUp", "scrollBackward");   // fingers; Android reports the
                                                            // multi-finger swipe only for 3+)
        DEFAULTS.put("3fingerSwipeRight", "nextWord");
        DEFAULTS.put("3fingerSwipeLeft", "previousWord");
        DEFAULTS.put("4fingerTap", "inputHelp");
        DEFAULTS.put("4fingerDoubleTap", "console");
        DEFAULTS.put("4fingerSwipeUp", "top");      // top of the page: the first row
        DEFAULTS.put("4fingerSwipeDown", "bottom");
        DEFAULTS.put("4fingerSwipeLeft", "focusNavBar");     // 2.2: the bars are reached on purpose
        DEFAULTS.put("4fingerSwipeRight", "focusStatusBar");
    }

    public static boolean isGesture(String key) {
        for (String[] g : GESTURES) if (g[0].equals(key)) return true;
        return false;
    }

    public static boolean isCommand(String id) {
        for (String c : COMMANDS) if (c.equals(id)) return true;
        return false;
    }

    public static String gestureName(String key) {
        for (String[] g : GESTURES) if (g[0].equals(key)) return g[1];
        return key;
    }

    /** Reads the saved changes: one "gesture=command" per line. Unknown names are skipped. */
    public static Map<String, String> parse(String saved) {
        Map<String, String> m = new LinkedHashMap<>();
        if (saved == null) return m;
        for (String line : saved.split("\n")) {
            int eq = line.indexOf('=');
            if (eq <= 0) continue;
            String g = line.substring(0, eq).trim(), c = line.substring(eq + 1).trim();
            if (isGesture(g) && isCommand(c)) m.put(g, c);
        }
        return m;
    }

    public static String serialize(Map<String, String> overrides) {
        StringBuilder sb = new StringBuilder();
        for (Map.Entry<String, String> e : overrides.entrySet()) {
            sb.append(e.getKey()).append('=').append(e.getValue()).append('\n');
        }
        return sb.toString();
    }

    /** The command a gesture runs: the user's change if there is one, else the default; null when none. */
    public static String resolve(String gesture, Map<String, String> overrides) {
        String c = overrides != null ? overrides.get(gesture) : null;
        if (c == null) c = DEFAULTS.get(gesture);
        if (c == null || NONE.equals(c)) return null;
        return c;
    }

    /** Sets a gesture's command, dropping the entry when it matches the default. */
    public static void assign(Map<String, String> overrides, String gesture, String command) {
        String def = DEFAULTS.get(gesture);
        if (def == null) def = NONE;
        if (command.equals(def)) overrides.remove(gesture);
        else overrides.put(gesture, command);
    }

    /**
     * The groups the Input gestures screen lists commands under, in NVDA's spirit: by what the
     * command does rather than in one flat list of sixty-odd entries. The grouping is for
     * navigation only; nothing about storage or resolution depends on it. The activity turns
     * each key into a translated heading.
     */
    public static final String[] GROUPS = {
            "navigation", "reading", "speech", "editing", "system", "menus", "addons",
    };

    /** Which group a command belongs to, or null for an id that is not a command. */
    public static String groupOf(String command) {
        if (command == null || NONE.equals(command)) return null;
        switch (command) {
            case "next": case "previous": case "up": case "down": case "current": case "focus":
            case "objNext": case "objPrevious": case "objParent": case "objChild":
            case "top": case "bottom": case "scrollForward": case "scrollBackward": case "autoScroll":
            case "focusNavBar": case "focusStatusBar": case "nodeActions": case "activate":
            case "title": case "readWindow":
            case "rotorNext": case "rotorPrevious":
                return "navigation";
            // Focus mode changes how the page is read, not where the navigator is, so it sits
            // with the reading commands rather than with the movement ones.
            case "sayAll": case "stop": case "nextWord": case "previousWord": case "spell":
            case "historyPrevious": case "historyNext": case "passThrough":
                return "reading";
            case "speechMode": case "ringNext": case "ringPrevious": case "ringUp": case "ringDown":
            case "fasterSpeech": case "slowerSpeech": case "speechViewer": case "symbolLevel":
            case "typedChars": case "typedWords": case "sayCap":
                return "speech";
            case "clearEdit": case "paste": case "copy": case "cut": case "selectAll":
            case "clipboard": case "copyLastPhrase":
                return "editing";
            case "back": case "home": case "recents": case "notifications": case "quickSettings":
            case "battery": case "time": case "date": case "quit": case "sleepMode":
            case "touchMode": case "tapInterrupt": case "inputHelp": case "addGame":
                return "system";
            case "menu": case "settings": case "inputGestures": case "console": case "addonStore":
            case "healthScan":
                return "menus";
            default:
                return null;
        }
    }

    /** The commands in one group, in the order Input gestures offers them. */
    public static List<String> commandsInGroup(String group) {
        List<String> out = new ArrayList<>();
        for (String c : COMMANDS) {
            if (group != null && group.equals(groupOf(c))) out.add(c);
        }
        return out;
    }

    /** The gestures that currently run this command, including ones the user moved here. */
    public static List<String> gesturesRunning(String command, Map<String, String> overrides) {
        return gesturesFor(command, overrides);
    }

    /** Whether any gesture at all still runs this command on this phone. */
    public static boolean hasBinding(String command, Map<String, String> overrides) {
        return !gesturesFor(command, overrides).isEmpty();
    }

    /**
     * Restores one command's gestures to their defaults, in both directions: the gestures NVDA
     * gives it come back to it, and any gesture the user moved here goes back to what it was.
     */
    public static void resetCommand(Map<String, String> overrides, String command) {
        if (overrides == null || command == null) return;
        java.util.Iterator<Map.Entry<String, String>> it = overrides.entrySet().iterator();
        while (it.hasNext()) {
            Map.Entry<String, String> e = it.next();
            String def = DEFAULTS.get(e.getKey());
            if (command.equals(def) || command.equals(e.getValue())) it.remove();
        }
    }

    /**
     * The Android API level this phone runs, set once by NvidiatorService.
     *
     * It decides which gestures exist here at all. Two-, three- and four-finger taps and the
     * three- and four-finger swipes are API 30 (Android 11); the two "double tap and hold"
     * gestures are API 31. Below those the system never sends the gesture, so offering it in
     * Input gestures is a promise the phone cannot keep, and counting it as a way into the menu
     * is worse: on Android 10 a user could move the one gesture that works, swipeDownRight, and
     * be left with no menu at all, because the app believed two gestures that cannot fire there
     * were still bound to it.
     */
    static int apiLevel = 30;

    /** Whether this phone can produce this gesture. */
    public static boolean available(String gesture) {
        if (gesture == null) return false;
        if (gesture.endsWith("DoubleTapHold")) return apiLevel >= 31;
        switch (gesture) {
            case "swipeRight": case "swipeLeft": case "swipeUp": case "swipeDown":
            case "swipeLeftRight": case "swipeRightLeft": case "swipeUpDown": case "swipeDownUp":
            case "swipeDownRight": case "swipeDownLeft": case "swipeUpLeft": case "swipeUpRight":
            case "swipeLeftUp": case "swipeLeftDown": case "swipeRightUp": case "swipeRightDown":
                return true;
            default:
                // Everything else in the table is a two-, three- or four-finger tap, or a
                // three- or four-finger swipe: API 30.
                return apiLevel >= 30;
        }
    }

    /** Gestures that currently run a command and that this phone can produce. */
    public static List<String> gesturesFor(String command, Map<String, String> overrides) {
        List<String> out = new ArrayList<>();
        for (String[] g : GESTURES) {
            if (!available(g[0])) continue;
            String c = resolve(g[0], overrides);
            if (command.equals(c)) out.add(g[0]);
        }
        return out;
    }

    /**
     * Whether a binding would leave no gesture for the NVDA menu. Input gestures refuses such a change,
     * so there is always a way to reach Exit.
     */
    public static boolean leavesNoMenu(Map<String, String> overrides) {
        return gesturesFor("menu", overrides).isEmpty();
    }
}
