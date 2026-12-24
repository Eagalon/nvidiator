// Nvidiator Android: NVDA's Input Gestures dialog, for touch gestures and keyboard commands.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
//
// Commands are listed under the group they belong to, as NVDA groups them, because sixty-odd
// entries in one flat list cannot be walked by ear. Each command shows what runs it now, touch
// gestures and keys alike, and says "unbound" when nothing does rather than hiding it: a command
// that loses its only gesture to a conflict must be visible, not silently gone.
//
// A gesture or key that already runs another command is not taken over quietly. The dialog names
// what it would displace and the user either takes it or cancels. Whatever the change, the NVDA
// menu keeps at least one way in across both kinds of binding, because Exit is reached from it.
package com.irondonkey.nvidiator;

import android.app.Activity;
import android.app.AlertDialog;
import android.os.Bundle;
import android.text.Editable;
import android.text.TextWatcher;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

public class InputGesturesActivity extends Activity {
    private Map<String, String> overrides;
    private Map<String, String> keyOverrides;
    private Map<String, String> keyDefaults;
    private LinearLayout list;
    private String filter = "";

    private String t(String k) { return UiText.get(this, k); }

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        overrides = GestureMap.parse(Prefs.s(this, Prefs.GESTURE_MAP, ""));
        keyOverrides = KeyMap.parse(Prefs.s(this, Prefs.KEY_MAP, ""));
        NvidiatorService s = NvidiatorService.get();
        keyDefaults = s != null ? s.keyboardDefaults() : new LinkedHashMap<>();
        LinearLayout col = Ui.page(this, t("inputGesturesTitle"));
        Ui.text(this, col, t("gestFilter"));
        EditText f = new EditText(this);
        f.setSingleLine(true);
        f.setTextColor(Ui.FG);
        f.setContentDescription(t("gestFilter"));
        f.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int a, int c, int d) {}
            @Override public void onTextChanged(CharSequence s, int a, int c, int d) {}
            @Override public void afterTextChanged(Editable s) { filter = s.toString().trim().toLowerCase(Locale.ROOT); fill(); }
        });
        col.addView(f);
        list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        col.addView(list);
        Ui.button(this, col, t("gestReset"), v -> new AlertDialog.Builder(this)
                .setTitle(t("gestResetTitle"))
                .setMessage(t("gestResetQuestion"))
                .setPositiveButton(t("yes"), (d, w) -> {
                    overrides.clear();
                    keyOverrides.clear();
                    save();
                    fill();
                })
                .setNegativeButton(t("no"), null)
                .show());
        Ui.button(this, col, t("close"), v -> finish());
        fill();
    }

    /** The name a command is spoken by. */
    private String commandLabel(String id) {
        if (id == null || GestureMap.NONE.equals(id)) return getString(R.string.gesture_unassigned);
        NvidiatorService s = NvidiatorService.get();
        String d = s != null ? s.commandDescription(id) : null;
        return d == null || d.isEmpty() ? id : d;
    }

    private String groupLabel(String group) {
        switch (group) {
            case "navigation": return getString(R.string.gest_group_navigation);
            case "reading": return getString(R.string.gest_group_reading);
            case "speech": return getString(R.string.gest_group_speech);
            case "editing": return getString(R.string.gest_group_editing);
            case "system": return getString(R.string.gest_group_system);
            case "menus": return getString(R.string.gest_group_menus);
            case "addons": return getString(R.string.gest_group_addons);
            default: return group;
        }
    }

    /** What runs this command now, touch and keyboard together. */
    private String bindingsText(String command) {
        List<String> parts = new ArrayList<>();
        for (String g : GestureMap.gesturesRunning(command, overrides)) parts.add(GestureMap.gestureName(g));
        for (String k : KeyMap.keysRunning(command, keyDefaults, keyOverrides)) parts.add(k);
        if (parts.isEmpty()) return getString(R.string.gest_cmd_unbound);
        StringBuilder sb = new StringBuilder();
        for (String p : parts) {
            if (sb.length() > 0) sb.append(", ");
            sb.append(p);
        }
        return sb.toString();
    }

    private void fill() {
        list.removeAllViews();
        for (String group : GestureMap.GROUPS) {
            List<String[]> rows = new ArrayList<>();
            for (String c : GestureMap.commandsInGroup(group)) {
                String label = commandLabel(c);
                String line = label + ": " + bindingsText(c);
                if (!filter.isEmpty() && !line.toLowerCase(Locale.ROOT).contains(filter)) continue;
                rows.add(new String[]{c, line});
            }
            if (rows.isEmpty()) continue;
            Ui.heading(this, list, groupLabel(group), 20);
            for (String[] r : rows) {
                Button btn = Ui.button(this, list, r[1], v -> openCommand(r[0]));
                btn.setContentDescription(r[1]);
            }
        }
        addonSection();
    }

    /** Add-on commands. Each one is tappable, so a gesture can be given to a command that was
     *  written for a keyboard shortcut - the way it worked before the Input gestures rework, and
     *  the way the Add-ons screen still does it (NVIDIATOR-16). */
    private void addonSection() {
        JSONArray addons = Addons.scriptList();
        List<String[]> rows = new ArrayList<>();
        for (int i = 0; i < addons.length(); i++) {
            JSONObject a = addons.optJSONObject(i);
            if (a == null) continue;
            JSONArray scripts = a.optJSONArray("scripts");
            if (scripts == null) continue;
            for (int j = 0; j < scripts.length(); j++) {
                JSONObject s = scripts.optJSONObject(j);
                if (s == null) continue;
                String doc = s.optString("doc", s.optString("script"));
                String line = doc + " (" + a.optString("summary", a.optString("name")) + "): "
                        + addonGestureText(s);
                if (!filter.isEmpty() && !line.toLowerCase(Locale.ROOT).contains(filter)) continue;
                rows.add(new String[]{a.optString("name"), s.optString("script"), doc, line});
            }
        }
        if (rows.isEmpty()) return;
        Ui.heading(this, list, getString(R.string.gesture_addon_section), 20);
        Ui.text(this, list, getString(R.string.gesture_addon_assign_hint));
        for (String[] r : rows) {
            Button btn = Ui.button(this, list, r[3], v -> AddonGesturePicker.pick(this, r[0], r[1], r[2], this::fill));
            btn.setContentDescription(r[3]);
        }
    }

    /** What runs this add-on command now: a gesture the person gave it, one it came with, or a key. */
    private String addonGestureText(JSONObject s) {
        String assigned = s.optString("assigned");
        if (!assigned.isEmpty()) {
            return getString(R.string.addons_touch_gesture_set, touchName(assigned));
        }
        String touch = s.optString("touch");
        if (!touch.isEmpty()) return getString(R.string.addons_touch_gesture, touchName(touch));
        String kb = s.optString("keyboard");
        if (!kb.isEmpty()) {
            return getString(R.string.addons_kb_gesture, kb.substring(Math.min(3, kb.length())));
        }
        return getString(R.string.addons_no_gesture);
    }

    /** The spoken name of a touch gesture identifier such as ts:flickUpRight. */
    private static String touchName(String tsId) {
        for (String[] g : GestureMap.GESTURES) {
            if (Addons.tsIdentifier(g[0]).equalsIgnoreCase(tsId)) return g[1];
        }
        return tsId;
    }

    /** One command: its bindings, a way to remove each, to add more, and to reset it. */
    private void openCommand(final String command) {
        final List<String> labels = new ArrayList<>();
        final List<Runnable> actions = new ArrayList<>();

        labels.add(getString(R.string.gest_cmd_reset));
        actions.add(() -> {
            GestureMap.resetCommand(overrides, command);
            KeyMap.resetCommand(keyOverrides, command, keyDefaults);
            save();
            fill();
            Ui.speak(getString(R.string.gest_cmd_reset) + ": " + commandLabel(command));
        });

        labels.add(getString(R.string.gest_cmd_add_touch));
        actions.add(() -> pickTouch(command));

        labels.add(getString(R.string.gest_cmd_add_key));
        actions.add(() -> pickKey(command));

        for (final String g : GestureMap.gesturesRunning(command, overrides)) {
            labels.add(getString(R.string.gest_cmd_remove, GestureMap.gestureName(g)));
            actions.add(() -> removeTouch(g, command));
        }
        for (final String k : KeyMap.keysRunning(command, keyDefaults, keyOverrides)) {
            labels.add(getString(R.string.gest_cmd_remove, k));
            actions.add(() -> removeKey(k, command));
        }

        new AlertDialog.Builder(this)
                .setTitle(commandLabel(command) + ": " + bindingsText(command))
                .setItems(labels.toArray(new String[0]), (d, which) -> actions.get(which).run())
                .setNegativeButton(t("cancel"), null)
                .show();
    }

    private void removeTouch(String gesture, String command) {
        String before = overrides.containsKey(gesture) ? overrides.get(gesture) : null;
        GestureMap.assign(overrides, gesture, GestureMap.NONE);
        if (!menuReachable()) {
            if (before == null) overrides.remove(gesture); else overrides.put(gesture, before);
            sayMenuRequired();
            return;
        }
        save();
        fill();
    }

    private void removeKey(String key, String command) {
        String before = keyOverrides.containsKey(key) ? keyOverrides.get(key) : null;
        KeyMap.assign(keyOverrides, key, KeyMap.NONE, keyDefaults.get(key));
        if (!menuReachable()) {
            if (before == null) keyOverrides.remove(key); else keyOverrides.put(key, before);
            sayMenuRequired();
            return;
        }
        save();
        fill();
    }

    /** Every touch gesture this phone can send, to give to this command. */
    private void pickTouch(final String command) {
        final List<String> ids = new ArrayList<>();
        final List<String> labels = new ArrayList<>();
        for (String[] g : GestureMap.GESTURES) {
            if (!GestureMap.available(g[0])) continue;
            String runs = GestureMap.resolve(g[0], overrides);
            if (command.equals(runs)) continue;
            String label = g[1] + ": " + (runs == null ? getString(R.string.gest_cmd_unbound) : commandLabel(runs));
            ids.add(g[0]);
            labels.add(label);
        }
        if (ids.isEmpty()) {
            Ui.speak(getString(R.string.gest_cmd_none));
            return;
        }
        new AlertDialog.Builder(this)
                .setTitle(getString(R.string.gest_cmd_add_touch) + ": " + commandLabel(command))
                .setItems(labels.toArray(new String[0]), (d, which) -> assignTouch(ids.get(which), command))
                .setNegativeButton(t("cancel"), null)
                .show();
    }

    /** Every key this build offers, to give to this command. */
    private void pickKey(final String command) {
        final List<String> ids = new ArrayList<>();
        final List<String> labels = new ArrayList<>();
        for (String k : KeyMap.keys(keyDefaults, keyOverrides)) {
            String runs = KeyMap.resolve(k, keyDefaults.get(k), keyOverrides);
            if (command.equals(runs)) continue;
            String label = k + ": " + (runs == null ? getString(R.string.gest_cmd_unbound) : commandLabel(runs));
            ids.add(k);
            labels.add(label);
        }
        if (ids.isEmpty()) {
            Ui.speak(getString(R.string.gest_cmd_none));
            return;
        }
        new AlertDialog.Builder(this)
                .setTitle(getString(R.string.gest_cmd_add_key) + ": " + commandLabel(command))
                .setItems(labels.toArray(new String[0]), (d, which) -> assignKey(ids.get(which), command))
                .setNegativeButton(t("cancel"), null)
                .show();
    }

    /** Gives a touch gesture to a command, naming what it would take it from. */
    private void assignTouch(final String gesture, final String command) {
        final String runs = GestureMap.resolve(gesture, overrides);
        final Runnable take = () -> {
            String before = overrides.containsKey(gesture) ? overrides.get(gesture) : null;
            GestureMap.assign(overrides, gesture, command);
            if (!menuReachable()) {
                if (before == null) overrides.remove(gesture); else overrides.put(gesture, before);
                sayMenuRequired();
                return;
            }
            save();
            fill();
            Ui.speak(GestureMap.gestureName(gesture) + ": " + commandLabel(command));
        };
        if (runs == null || runs.equals(command)) {
            take.run();
            return;
        }
        new AlertDialog.Builder(this)
                .setTitle(getString(R.string.gest_cmd_conflict_title))
                .setMessage(getString(R.string.gest_cmd_conflict, GestureMap.gestureName(gesture),
                        commandLabel(runs), commandLabel(command)))
                .setPositiveButton(getString(R.string.gest_cmd_assign), (d, w) -> take.run())
                .setNegativeButton(t("cancel"), null)
                .show();
    }

    /** Gives a key to a command, the same way. */
    private void assignKey(final String key, final String command) {
        final String runs = KeyMap.resolve(key, keyDefaults.get(key), keyOverrides);
        final Runnable take = () -> {
            String before = keyOverrides.containsKey(key) ? keyOverrides.get(key) : null;
            KeyMap.assign(keyOverrides, key, command, keyDefaults.get(key));
            if (!menuReachable()) {
                if (before == null) keyOverrides.remove(key); else keyOverrides.put(key, before);
                sayMenuRequired();
                return;
            }
            save();
            fill();
            Ui.speak(key + ": " + commandLabel(command));
        };
        if (runs == null || runs.equals(command)) {
            take.run();
            return;
        }
        new AlertDialog.Builder(this)
                .setTitle(getString(R.string.gest_cmd_conflict_title))
                .setMessage(getString(R.string.gest_cmd_conflict, key, commandLabel(runs), commandLabel(command)))
                .setPositiveButton(getString(R.string.gest_cmd_assign), (d, w) -> take.run())
                .setNegativeButton(t("cancel"), null)
                .show();
    }

    /** The menu must keep one way in across both kinds of binding. */
    private boolean menuReachable() {
        return KeyMap.menuReachable(overrides, keyDefaults, keyOverrides);
    }

    private void sayMenuRequired() {
        Sounds.play("error");
        Ui.speak(getString(R.string.gesture_menu_required));
        new AlertDialog.Builder(this).setMessage(getString(R.string.gesture_menu_required))
                .setPositiveButton(t("ok"), null).show();
    }

    private void save() {
        Prefs.put(this, Prefs.GESTURE_MAP, GestureMap.serialize(overrides));
        Prefs.put(this, Prefs.KEY_MAP, KeyMap.serialize(keyOverrides));
        NvidiatorService s = NvidiatorService.get();
        if (s != null) s.reloadGestures();
    }
}
