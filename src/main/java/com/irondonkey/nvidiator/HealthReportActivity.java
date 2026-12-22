// Nvidiator Android: the report of "Scan for problems": what was found, what was fixed, and
// what still needs the user, each with a button to the place that fixes it when there is one.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.widget.LinearLayout;

import org.json.JSONArray;
import org.json.JSONObject;

public class HealthReportActivity extends Activity {
    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        LinearLayout col = Ui.page(this, getString(R.string.menu_health_scan));
        JSONObject rep;
        try { rep = new JSONObject(getIntent().getStringExtra("report")); }
        catch (Throwable e) { rep = new JSONObject(); }
        JSONArray ps = rep.optJSONArray("problems");
        if (ps == null) ps = new JSONArray();
        if (ps.length() == 0) {
            Ui.text(this, col, getString(R.string.health_none));
        } else {
            Ui.text(this, col, getString(R.string.health_done, ps.length(), rep.optInt("fixedCount")));
            // Fixed first, then what still needs the user: the short list they can act on is last,
            // so it is where they end up after reading.
            for (int pass = 0; pass < 2; pass++) {
                boolean fixedPass = pass == 1;
                boolean any = false;
                for (int i = 0; i < ps.length(); i++) {
                    JSONObject p = ps.optJSONObject(i);
                    if (p == null || p.optBoolean("fixed") != fixedPass) continue;
                    if (!any) {
                        Ui.heading(this, col, fixedPass ? getString(R.string.health_fixed_heading)
                                : getString(R.string.health_needs_heading), 20);
                        any = true;
                    }
                    Ui.heading(this, col, p.optString("summary"), 18);
                    String d = p.optString("detail");
                    if (!d.isEmpty()) Ui.text(this, col, d);
                    final String action = p.optString("action");
                    if (!action.isEmpty()) {
                        String label = p.optString("actionLabel", "");
                        if (label.isEmpty()) label = getString(R.string.health_fix_it);
                        Ui.button(this, col, label, v -> runAction(action));
                    }
                }
            }
        }
        Ui.button(this, col, UiText.get(this, "close"), v -> finish());
    }

    /** Opens the phone screen that fixes what the report just described. Nothing here changes a
     *  setting itself: battery and notifications are the user's to allow, so the report hands
     *  them the right screen instead of asking them to find it. */
    private void runAction(String action) {
        try {
            Intent i;
            switch (action) {
                case "battery":
                    i = new Intent(android.provider.Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                            android.net.Uri.parse("package:" + getPackageName()));
                    break;
                case "notifications":
                    i = new Intent(android.provider.Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                            .putExtra(android.provider.Settings.EXTRA_APP_PACKAGE, getPackageName());
                    break;
                case "tts":
                    i = new Intent("com.android.settings.TTS_SETTINGS");
                    break;
                case "storage":
                    i = new Intent(android.provider.Settings.ACTION_INTERNAL_STORAGE_SETTINGS);
                    break;
                case "addons":
                    i = new Intent(this, AddonStoreActivity.class);
                    break;
                default:
                    return;
            }
            startActivity(i);
        } catch (Throwable t) {
            Ui.speak(getString(R.string.health_action_missing));
        }
    }
}
