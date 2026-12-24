// Nvidiator Android: choosing the touch gesture that runs one add-on command.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
//
// Two screens offer this: Input gestures, and the Add-ons screen. They must offer the same thing -
// every gesture that is still the person's to give, and never one that opens the NVDA menu - so the
// list lives here once rather than twice. NVIDIATOR-16: assignment was reachable from one screen
// only, and from the other it looked like the capability had been taken away.
package com.irondonkey.nvidiator;

import android.app.Activity;
import android.app.AlertDialog;

import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

final class AddonGesturePicker {

    private AddonGesturePicker() {
    }

    /** Shows the gesture list for one add-on command, assigns what was picked, then runs done. */
    static void pick(final Activity a, final String addon, final String script, final String doc,
                     final Runnable done) {
        Map<String, String> overrides = GestureMap.parse(Prefs.s(a, Prefs.GESTURE_MAP, ""));
        final List<String> ids = new ArrayList<>();
        List<String> labels = new ArrayList<>();
        for (String[] g : GestureMap.GESTURES) {
            String cmd = GestureMap.resolve(g[0], overrides);
            if ("menu".equals(cmd)) continue; // always keep a way to open the NVDA menu
            ids.add(g[0]);
            String current = cmd == null ? a.getString(R.string.addons_gesture_free) : commandLabel(cmd);
            labels.add(g[1] + " - " + current);
        }
        new AlertDialog.Builder(a)
                .setTitle(a.getString(R.string.addons_pick, doc))
                .setMessage(a.getString(R.string.addons_assign_note))
                .setItems(labels.toArray(new String[0]), (d, which) -> {
                    final String key = ids.get(which);
                    new Thread(() -> {
                        NvdaPy.ensure(a);
                        JSONObject r = Addons.assignScript(addon, script, Addons.tsIdentifier(key));
                        final String err = r.optString("error");
                        final String name = GestureMap.gestureName(key);
                        a.runOnUiThread(() -> {
                            if (!err.isEmpty()) {
                                Ui.speak(err);
                                return;
                            }
                            Ui.speak(a.getString(R.string.addons_assigned, name));
                            if (done != null) done.run();
                        });
                    }, "addon-gesture").start();
                })
                .setNegativeButton(UiText.get(a, "cancel"), null)
                .show();
    }

    /** The name a command is spoken by, the same one Input gestures uses. */
    private static String commandLabel(String id) {
        NvidiatorService s = NvidiatorService.get();
        String d = s != null ? s.commandDescription(id) : null;
        return d == null || d.isEmpty() ? id : d;
    }
}
