// Nvidiator Android: the NVDA menu, with NVDA's own menu wording (gui/__init__.py).
// Each item also says which gesture or key opens it, which NVDA's menu does not.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.widget.LinearLayout;

import org.json.JSONArray;
import org.json.JSONObject;

public class NvdaMenuActivity extends Activity {
    /** The menu on screen right now, so the service can tell whether the gesture opened it. */
    static java.lang.ref.WeakReference<NvdaMenuActivity> live =
            new java.lang.ref.WeakReference<>(null);
    private String section = "";

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        live = new java.lang.ref.WeakReference<>(this);
        section = getIntent().getStringExtra("section");
        if (section == null) section = "";
        build();
    }

    private String t(String k) { return UiText.get(this, k); }

    private void open(Class<?> cls) {
        startActivity(new Intent(this, cls));
        finish();
    }

    private void sub(String s) {
        Intent i = new Intent(this, NvdaMenuActivity.class);
        i.putExtra("section", s);
        startActivity(i);
    }

    /** Every NVDA menu page on screen, so choosing an entry closes the whole menu as NVDA does. */
    private static final java.util.List<java.lang.ref.WeakReference<NvdaMenuActivity>> pages =
            new java.util.ArrayList<>();

    private static void closeAll() {
        for (java.lang.ref.WeakReference<NvdaMenuActivity> r : new java.util.ArrayList<>(pages)) {
            NvdaMenuActivity a = r.get();
            if (a != null && !a.isFinishing()) a.finish();
        }
        pages.clear();
    }

    private void openAndClose(Class<?> cls) {
        startActivity(new Intent(this, cls));
        closeAll();
    }

    private void build() {
        pages.add(new java.lang.ref.WeakReference<>(this));
        LinearLayout col;
        switch (section) {
            case "preferences":
                // NVDA's Preferences menu: its own entries, then whatever add-ons put in
                // gui.mainFrame.sysTrayIcon.preferencesMenu, at the place they put it.
                col = Ui.page(this, t("menuPreferences"));
                fillMenu(col, "preferences");
                break;
            case "tools":
                // NVDA's Tools menu: NVDA's own entries in NVDA's order, then every entry
                // add-ons appended or inserted, sub-menus as sub-menus.
                col = Ui.page(this, t("menuTools"));
                fillMenu(col, "tools");
                break;
            case "submenu":
                col = Ui.page(this, getIntent().getStringExtra("title"));
                try {
                    addRows(col, new JSONArray(getIntent().getStringExtra("rows")));
                } catch (Throwable ignored) {
                }
                break;
            case "help":
                col = Ui.page(this, t("menuHelp"));
                Ui.item(this, col, getString(R.string.tutorial_title), getString(R.string.hint_tutorial), v -> openAndClose(TutorialActivity.class));
                Ui.item(this, col, t("menuQuickRef"), getString(R.string.hint_quick_ref), v -> {
                    Intent i = new Intent(this, TutorialActivity.class);
                    i.putExtra("quickRef", true);
                    startActivity(i);
                    closeAll();
                });
                Ui.item(this, col, t("menuWhatsNew"), null, v -> {
                    Intent i = new Intent(this, AboutActivity.class);
                    i.putExtra("changelog", true);
                    startActivity(i);
                    closeAll();
                });
                Ui.item(this, col, t("menuLicense"), null, v -> {
                    Intent i = new Intent(this, AboutActivity.class);
                    i.putExtra("license", true);
                    startActivity(i);
                    closeAll();
                });
                Ui.item(this, col, t("menuWelcome"), null, v -> openAndClose(WelcomeActivity.class));
                Ui.item(this, col, t("menuAbout"), null, v -> openAndClose(AboutActivity.class));
                fillMenu(col, "help");
                break;
            case "exit":
                col = Ui.page(this, t("exitTitle"));
                Ui.text(this, col, t("exitQuestion"));
                Ui.item(this, col, t("exitExit"), getString(R.string.hint_exit), v -> {
                    closeAll();
                    NvidiatorService s = NvidiatorService.get();
                    if (s != null) s.exitScreenReader(false);
                });
                Ui.item(this, col, getString(R.string.exit_to_talkback),
                        getString(NvidiatorService.hasSecureSettings(this) ? R.string.hint_exit_talkback : R.string.hint_exit_talkback_no_perm), v -> {
                    closeAll();
                    NvidiatorService s = NvidiatorService.get();
                    if (s != null) s.exitScreenReader(true);
                });
                Ui.item(this, col, t("exitRestart"), getString(R.string.hint_restart), v -> {
                    closeAll();
                    NvidiatorService s = NvidiatorService.get();
                    if (s != null) s.restartNvda();
                });
                Ui.button(this, col, t("cancel"), v -> finish());
                break;
            default:
                // NVDA's menu, in NVDA's order: Preferences, Tools, Help, then the
                // configuration entries, then Exit.
                col = Ui.page(this, getString(R.string.menu_title));
                Ui.text(this, col, getString(R.string.menu_intro));
                NvidiatorService svc = NvidiatorService.get();
                boolean coreModeNow = (svc != null && svc.isInCoreMode()) || NvdaPy.frozen() || !NvdaPy.ready();
                if (coreModeNow) {
                    // Core mode: the full reader is not answering. Recovery - remove the
                    // add-on at fault, reboot - is one tap away, right at the top.
                    Ui.item(this, col, getString(R.string.recovery_title),
                            getString(R.string.recovery_menu_hint), v -> openAndClose(RecoveryActivity.class));
                }
                Ui.item(this, col, t("menuPreferences"), null, v -> sub("preferences"));
                Ui.item(this, col, t("menuTools"), null, v -> sub("tools"));
                Ui.item(this, col, t("menuHelp"), null, v -> sub("help"));
                Ui.item(this, col, t("menuResetConfig"), getString(R.string.hint_reset_config), v -> {
                    String engine = Prefs.s(this, Prefs.ENGINE, "");
                    Prefs.get(this).edit().clear().putInt("starts", 3).putString(Prefs.ENGINE, engine).apply();
                    NvidiatorService s = NvidiatorService.get();
                    if (s != null) s.reloadSettings();
                    Ui.speak(getString(R.string.config_reset));
                    closeAll();
                });
                Ui.item(this, col, t("menuSaveConfig"), getString(R.string.hint_save_config), v -> {
                    Ui.speak(getString(R.string.config_saved));
                    closeAll();
                });
                Ui.item(this, col, t("menuExit"), getString(R.string.hint_exit_menu), v -> sub("exit"));
                break;
        }
    }

    @Override
    protected void onDestroy() {
        for (java.util.Iterator<java.lang.ref.WeakReference<NvdaMenuActivity>> it = pages.iterator(); it.hasNext(); ) {
            NvdaMenuActivity a = it.next().get();
            if (a == null || a == this) it.remove();
        }
        super.onDestroy();
    }

    /** Adds the rows of one of NVDA's menus (as the Python side holds it) below col. */
    private void fillMenu(LinearLayout col, String which) {
        LinearLayout holder = new LinearLayout(this);
        holder.setOrientation(LinearLayout.VERTICAL);
        col.addView(holder);
        new Thread(() -> {
            NvdaPy.ensure(this);
            JSONArray rows = new JSONArray();
            try {
                rows = new JSONArray(NvdaPy.menuTree(which));
            } catch (Throwable ignored) {
            }
            final JSONArray r = rows;
            runOnUiThread(() -> {
                if (isFinishing()) return;
                holder.removeAllViews();
                if (r.length() == 0 && "preferences".equals(which)) {
                    try {
                        r.put(new JSONObject().put("label", t("menuSettings")).put("action", "settings"));
                        r.put(new JSONObject().put("label", t("menuInputGestures")).put("action", "inputGestures"));
                    } catch (Throwable ignored) {
                    }
                }
                if (r.length() == 0 && "tools".equals(which)) {
                    // Python is not up yet: NVDA's own Tools entries still open.
                    try {
                        r.put(new JSONObject().put("label", t("menuSpeechViewer")).put("action", "speechViewer"));
                        r.put(new JSONObject().put("label", t("menuAddonStore")).put("action", "addonStore"));
                        r.put(new JSONObject().put("label", t("menuPythonConsole")).put("action", "pythonConsole"));
                    } catch (Throwable ignored) {
                    }
                }
                addRows(holder, r);
            });
        }).start();
    }

    private void addRows(LinearLayout col, JSONArray rows) {
        for (int i = 0; i < rows.length(); i++) {
            JSONObject m = rows.optJSONObject(i);
            if (m == null) continue;
            final String label = m.optString("label");
            final String kind = m.optString("kind", "item");
            final String action = m.optString("action", "");
            final int id = m.optInt("id");
            android.widget.Button b;
            if ("submenu".equals(kind)) {
                final String json = String.valueOf(m.optJSONArray("items"));
                b = Ui.item(this, col, label, null, v -> {
                    Intent in = new Intent(this, NvdaMenuActivity.class);
                    in.putExtra("section", "submenu");
                    in.putExtra("title", label);
                    in.putExtra("rows", json);
                    startActivity(in);
                });
                b.setContentDescription(label + ", " + getString(R.string.menu_submenu));
            } else if (!action.isEmpty()) {
                b = Ui.item(this, col, label, null, v -> runAction(action));
            } else {
                String desc = label;
                if ("check".equals(kind)) {
                    desc += ", " + getString(m.optBoolean("checked") ? R.string.menu_checked : R.string.menu_not_checked);
                }
                b = Ui.item(this, col, label, null, v -> runToolsMenuItem(id));
                b.setContentDescription(desc);
                if (!m.optBoolean("enabled", true)) b.setEnabled(false);
            }
        }
    }

    /** NVDA's own menu entries, opened natively. */
    private void runAction(String action) {
        switch (action) {
            case "viewLog": openAndClose(LogViewerActivity.class); break;
            case "speechViewer": openAndClose(SpeechViewerActivity.class); break;
            case "addonStore": openAndClose(AddonStoreActivity.class); break;
            case "pythonConsole": openAndClose(PythonConsoleActivity.class); break;
            case "settings": openAndClose(SettingsActivity.class); break;
            case "speechDict": openAndClose(SettingsActivity.class); break;
            case "inputGestures": openAndClose(InputGesturesActivity.class); break;
            default: break;
        }
    }

    private void runToolsMenuItem(int id) {
        // NVDA closes its menu when an entry is chosen, then runs the entry.
        final android.content.Context app = getApplicationContext();
        closeAll();
        new Thread(() -> {
            try {
                JSONObject r = new JSONObject(NvdaPy.runToolsMenuItem(id));
                if (!r.optBoolean("ok")) {
                    final String err = r.optString("error", "");
                    if (!err.isEmpty()) {
                        Ui.speak(err);
                    }
                }
            } catch (Throwable ignored) {
            }
        }).start();
    }
}
