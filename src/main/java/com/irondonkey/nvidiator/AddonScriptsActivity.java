// Nvidiator Android: the Add-ons screen in the NVDA menu. Every installed add-on is listed with
// its status, and while one is running its scripts can be run straight from here - for add-ons
// written for keyboard shortcuts there is no key on a phone, so a script can also be given a
// touch gesture: assign one and the gesture runs that script (the add-on runs first, before the
// gesture's own command). Gestures that open the NVDA menu are never offered, so the menu stays
// reachable. Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.app.Activity;
import android.app.AlertDialog;
import android.os.Bundle;
import android.widget.LinearLayout;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

public class AddonScriptsActivity extends Activity {
    private LinearLayout list;

    private String t(String k) { return UiText.get(this, k); }

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        LinearLayout col = Ui.page(this, getString(R.string.addons_title));
        Ui.text(this, col, getString(R.string.addons_intro));
        list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        col.addView(list);
        Ui.button(this, col, t("close"), v -> finish());
        fillAsync();
    }

    private void fillAsync() {
        new Thread(() -> {
            NvdaPy.ensure(this);
            JSONArray a = Addons.scriptList();
            runOnUiThread(() -> fill(a));
        }).start();
    }

    private String statusLine(JSONObject o) {
        String s = o.optString("status");
        if ("failed".equals(s)) return t("statusDisabled") + ". " + o.optString("failure");
        if ("disabled".equals(s)) return o.optBoolean("running") ? t("statusDisablePending") : t("statusDisabled");
        return o.optBoolean("running") ? t("statusEnabled") : t("statusEnablePending");
    }

    /** The gesture line under a script: what runs it now, or what to do about it. */
    private String gestureHint(JSONObject s) {
        String assigned = s.optString("assigned");
        String touch = s.optString("touch");
        String kb = s.optString("keyboard");
        String show = !assigned.isEmpty() ? assigned : touch;
        if (!show.isEmpty()) {
            String name = touchName(show);
            return assigned.isEmpty()
                    ? getString(R.string.addons_touch_gesture, name)
                    : getString(R.string.addons_touch_gesture_set, name);
        }
        if (!kb.isEmpty()) return getString(R.string.addons_kb_gesture, kb.substring(Math.min(3, kb.length())));
        return getString(R.string.addons_no_gesture);
    }

    private void fill(JSONArray a) {
        list.removeAllViews();
        if (a.length() == 0) {
            Ui.text(this, list, getString(R.string.addons_none));
            return;
        }
        for (int i = 0; i < a.length(); i++) {
            JSONObject o = a.optJSONObject(i);
            if (o == null) continue;
            final String name = o.optString("name");
            final String summary = o.optString("summary", name);
            Ui.heading(this, list, summary + " " + o.optString("version"), 18);
            Ui.text(this, list, statusLine(o));
            String status = o.optString("status");
            if (!o.optBoolean("running") && ("disabled".equals(status) || "failed".equals(status))) {
                Ui.button(this, list, getString(R.string.addons_turn_on), v -> turnOn(name, summary));
            }
            JSONArray scripts = o.optJSONArray("scripts");
            if (!o.optBoolean("running")) {
                Ui.text(this, list, getString(R.string.addons_not_running));
                continue;
            }
            if (scripts == null || scripts.length() == 0) {
                Ui.text(this, list, getString(R.string.addons_no_scripts));
                continue;
            }
            for (int j = 0; j < scripts.length(); j++) {
                JSONObject s = scripts.optJSONObject(j);
                if (s == null) continue;
                final String script = s.optString("script");
                final String doc = s.optString("doc", script);
                Ui.button(this, list, doc, v -> scriptActions(name, summary, script, doc, s))
                        .setContentDescription(doc + ", " + gestureHint(s));
                Ui.text(this, list, gestureHint(s));
            }
        }
    }

    /** Run, assign a gesture, or remove the assigned one. */
    private void scriptActions(String addon, String summary, String script, String doc, JSONObject s) {
        List<String> labels = new ArrayList<>();
        labels.add(getString(R.string.addons_run) + ", " + doc);
        labels.add(getString(R.string.addons_assign) + ", " + doc);
        boolean canRemove = !s.optString("assigned").isEmpty();
        if (canRemove) labels.add(getString(R.string.addons_remove) + ", " + doc);
        final boolean remove = canRemove;
        new AlertDialog.Builder(this)
                .setTitle(doc)
                .setItems(labels.toArray(new String[0]), (d, which) -> {
                    if (which == 0) runScript(addon, script, doc);
                    else if (which == 1) pickGesture(addon, script, doc);
                    else if (remove) unassign(addon, script);
                })
                .setNegativeButton(t("cancel"), null)
                .show();
    }

    /** Turns a disabled or failed add-on back on and reloads the add-ons, so it can be run. */
    private void turnOn(String addon, String summary) {
        Ui.speak(getString(R.string.addons_turning_on));
        new Thread(() -> {
            NvdaPy.ensure(this);
            Addons.setEnabled(addon, true);
            Addons.restart();
            runOnUiThread(this::fillAsync);
        }).start();
    }

    private void runScript(String addon, String script, String doc) {
        new Thread(() -> {
            NvdaPy.ensure(this);
            JSONObject r = Addons.runScript(addon, script);
            if (r.optBoolean("ok")) return; // the script's own speech is the answer
            String msg = r.optString("failed");
            if (msg.isEmpty()) msg = r.optString("reason");
            else if (!r.optString("reason").isEmpty()) msg += ". " + r.optString("reason");
            if (msg.isEmpty()) msg = getString(R.string.addons_run_failed);
            final String m = msg;
            runOnUiThread(() -> error(m));
        }).start();
    }

    /** The gesture list: every touch gesture, except the ones that open the NVDA menu. */
    private void pickGesture(String addon, String script, String doc) {
        Map<String, String> overrides = GestureMap.parse(Prefs.s(this, Prefs.GESTURE_MAP, ""));
        final List<String> ids = new ArrayList<>();
        List<String> labels = new ArrayList<>();
        // Also offer real keyboard shortcut options alongside touch gestures.
        String[][] kbShortcuts = {
            {"kb:nvda+alt+1", "Keyboard: NVDA+Alt+1"},
            {"kb:nvda+alt+2", "Keyboard: NVDA+Alt+2"},
            {"kb:nvda+alt+3", "Keyboard: NVDA+Alt+3"},
            {"kb:nvda+alt+4", "Keyboard: NVDA+Alt+4"},
            {"kb:nvda+alt+5", "Keyboard: NVDA+Alt+5"},
            {"kb:nvda+shift+1", "Keyboard: NVDA+Shift+1"},
            {"kb:nvda+shift+2", "Keyboard: NVDA+Shift+2"},
            {"kb:nvda+shift+3", "Keyboard: NVDA+Shift+3"},
        };
        for (String[] k : kbShortcuts) {
            ids.add(k[0]);
            labels.add(k[1]);
        }
        for (String[] g : GestureMap.GESTURES) {
            String cmd = GestureMap.resolve(g[0], overrides);
            if ("menu".equals(cmd)) continue; // always keep a way to open the NVDA menu
            ids.add(g[0]);
            String current = cmd == null
                    ? getString(R.string.addons_gesture_free)
                    : commandLabel(cmd);
            labels.add(g[1] + " - " + current);
        }
        new AlertDialog.Builder(this)
                .setTitle(getString(R.string.addons_pick, doc))
                .setMessage(getString(R.string.addons_assign_note))
                .setItems(labels.toArray(new String[0]), (d, which) -> {
                    final String key = ids.get(which);
                    new Thread(() -> {
                        NvdaPy.ensure(this);
                        JSONObject r = Addons.assignScript(addon, script, Addons.tsIdentifier(key));
                        final String err = r.optString("error");
                        final String gestureName = GestureMap.gestureName(key);
                        runOnUiThread(() -> {
                            if (!err.isEmpty()) { error(err); return; }
                            Ui.speak(getString(R.string.addons_assigned, gestureName));
                            fillAsync();
                        });
                    }).start();
                })
                .setNegativeButton(t("cancel"), null)
                .show();
    }

    private void unassign(String addon, String script) {
        new Thread(() -> {
            Addons.unassignScript(addon, script);
            runOnUiThread(() -> {
                Ui.speak(getString(R.string.addons_unassigned));
                fillAsync();
            });
        }).start();
    }

    private String commandLabel(String id) {
        NvidiatorService s = NvidiatorService.get();
        String d = s != null ? s.commandDescription(id) : null;
        return d == null || d.isEmpty() ? id : d;
    }

    /** The spoken name of a touch gesture identifier such as ts:flickUpRight. */
    private static String touchName(String tsId) {
        for (String[] g : GestureMap.GESTURES) {
            if (Addons.tsIdentifier(g[0]).equalsIgnoreCase(tsId)) return g[1];
        }
        return tsId;
    }

    private void error(String msg) {
        Sounds.play("error");
        new AlertDialog.Builder(this).setTitle(t("error")).setMessage(msg).setPositiveButton(t("ok"), null).show();
    }
}
