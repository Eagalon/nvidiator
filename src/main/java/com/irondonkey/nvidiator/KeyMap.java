// Nvidiator Android: NVDA's key commands, rebindable the same way touch gestures are.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
//
// Plain Java (no Android classes) so it can be tested on a computer.
//
// The defaults are not here: they are NVDA's own keyboard layout, which the service derives from
// the key table it has always used, and it hands them in. What lives here is the user's changes,
// and the rules that apply to them, so that keyboard bindings get the same treatment as touch
// ones: conflicts are visible, a command can be reset on its own, and the menu keeps a way in.
package com.irondonkey.nvidiator;

import java.util.ArrayList;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public final class KeyMap {
    private KeyMap() {}

    public static final String NONE = GestureMap.NONE;

    /** Whether this looks like one of our key gestures, e.g. "NVDA+s" or "NVDA+control+z". */
    public static boolean isKeyGesture(String g) {
        return g != null && g.startsWith("NVDA+") && g.indexOf('=') < 0 && g.length() > 5;
    }

    /** The user's keyboard changes, from the stored string. */
    public static Map<String, String> parse(String saved) {
        Map<String, String> m = new LinkedHashMap<>();
        if (saved == null) return m;
        for (String line : saved.split("\n")) {
            int eq = line.indexOf('=');
            if (eq <= 0) continue;
            String g = line.substring(0, eq).trim(), c = line.substring(eq + 1).trim();
            if (isKeyGesture(g) && (NONE.equals(c) || !c.isEmpty())) m.put(g, c);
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

    /** The command a key gesture runs: the user's choice, else NVDA's default, else null. */
    public static String resolve(String keyGesture, String defaultCommand, Map<String, String> overrides) {
        String c = overrides != null ? overrides.get(keyGesture) : null;
        if (c == null) c = defaultCommand;
        if (c == null || NONE.equals(c)) return null;
        return c;
    }

    /** Binds a key gesture, dropping the change when it is the default again. */
    public static void assign(Map<String, String> overrides, String keyGesture, String command,
                              String defaultCommand) {
        if (overrides == null || keyGesture == null) return;
        String def = defaultCommand == null ? NONE : defaultCommand;
        String want = command == null ? NONE : command;
        if (want.equals(def)) overrides.remove(keyGesture);
        else overrides.put(keyGesture, want);
    }

    /** Restores one command's keys to their defaults, in both directions. */
    public static void resetCommand(Map<String, String> overrides, String command, Map<String, String> defaults) {
        if (overrides == null || command == null) return;
        Iterator<Map.Entry<String, String>> it = overrides.entrySet().iterator();
        while (it.hasNext()) {
            Map.Entry<String, String> e = it.next();
            String def = defaults == null ? null : defaults.get(e.getKey());
            if (command.equals(def) || command.equals(e.getValue())) it.remove();
        }
    }

    /** Every key gesture the app knows, whether or not the user changed it. */
    public static List<String> keys(Map<String, String> defaults, Map<String, String> overrides) {
        List<String> out = new ArrayList<>();
        if (defaults != null) out.addAll(defaults.keySet());
        if (overrides != null) {
            for (String k : overrides.keySet()) if (!out.contains(k)) out.add(k);
        }
        return out;
    }

    /** The keys that run a command now. */
    public static List<String> keysRunning(String command, Map<String, String> defaults, Map<String, String> overrides) {
        List<String> out = new ArrayList<>();
        for (String k : keys(defaults, overrides)) {
            String def = defaults == null ? null : defaults.get(k);
            if (command != null && command.equals(resolve(k, def, overrides))) out.add(k);
        }
        return out;
    }

    /** Whether any key still runs this command. */
    public static boolean hasBinding(String command, Map<String, String> defaults, Map<String, String> overrides) {
        return !keysRunning(command, defaults, overrides).isEmpty();
    }

    /**
     * Whether the NVDA menu can still be opened at all. Touch gestures and keys are both
     * rebindable now, so the rule that a user must never be left with no way into the menu has
     * to look at both: a touch gesture that exists on this phone, or a key.
     */
    public static boolean menuReachable(Map<String, String> touchOverrides,
                                        Map<String, String> keyDefaults, Map<String, String> keyOverrides) {
        return GestureMap.hasBinding("menu", touchOverrides) || hasBinding("menu", keyDefaults, keyOverrides);
    }
}
