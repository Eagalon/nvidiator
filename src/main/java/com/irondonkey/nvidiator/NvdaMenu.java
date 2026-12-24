// Nvidiator Android: the Nvidiator menu (NVDA's menu, NVDA's wording from gui/__init__.py).
// One menu, drawn either in its own screen (NvdaMenuActivity, inside the app) or over any
// other app by the screen reader itself (NvidiatorService), so it opens from anywhere.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.content.Context;
import android.content.Intent;
import android.widget.LinearLayout;

import org.json.JSONArray;
import org.json.JSONObject;

final class NvdaMenu {
    /** Where the menu is drawn: its own activity, or an overlay over other apps. */
    interface Host {
        Context ctx();
        /** Starts a new page with this title and returns the column to fill. */
        LinearLayout page(String title);
        /** Opens a sub page of the menu. */
        void sub(String section, String title, String rows);
        /** Goes back one page (Cancel). */
        void back();
        /** Closes the whole menu, as NVDA does when an entry is chosen. */
        void closeAll();
        /** Opens a screen of the app and closes the menu. */
        void openAndClose(Intent i);
        boolean gone();
        void ui(Runnable r);
    }

    private final Host h;
    private final Context c;

    NvdaMenu(Host h) {
        this.h = h;
        this.c = h.ctx();
    }

    private String t(String k) { return UiText.get(c, k); }
    private String s(int id) { return c.getString(id); }
    private void open(Class<?> cls) { h.openAndClose(new Intent(c, cls)); }
    private void open(Class<?> cls, String extra) {
        Intent i = new Intent(c, cls);
        i.putExtra(extra, true);
        h.openAndClose(i);
    }

    /** Report a bug or send feedback, opened from the menu wherever it was drawn. */
    private void openReport(String kind) {
        Intent i = new Intent(c, ReportActivity.class);
        i.putExtra(ReportActivity.EXTRA_KIND, kind);
        i.putExtra(ReportActivity.EXTRA_SCREEN, t("menuHelp"));
        h.openAndClose(i);
    }

    void build(String section, String title, String rowsJson) {
        if (section == null) section = "";
        LinearLayout col;
        switch (section) {
            case "preferences":
                col = h.page(t("menuPreferences"));
                fillMenu(col, "preferences");
                break;
            case "tools":
                col = h.page(t("menuTools"));
                fillMenu(col, "tools");
                // Scan for problems used to be a row in the smaller menu the service drew over
                // other apps. That menu is gone, so the entry lives here, where both hosts show
                // it, and "healthScan" is a bindable command in Input gestures as well.
                Ui.item(c, col, s(R.string.menu_health_scan), null, v -> {
                    h.closeAll();
                    NvidiatorService sv = NvidiatorService.get();
                    if (sv != null) sv.scanForProblems();
                });
                break;
            case "submenu":
                col = h.page(title);
                try {
                    addRows(col, new JSONArray(rowsJson));
                } catch (Throwable ignored) {
                }
                break;
            case "help":
                col = h.page(t("menuHelp"));
                Ui.item(c, col, s(R.string.tutorial_title), s(R.string.hint_tutorial), v -> open(TutorialActivity.class));
                Ui.item(c, col, t("menuQuickRef"), s(R.string.hint_quick_ref), v -> open(TutorialActivity.class, "quickRef"));
                Ui.item(c, col, t("menuWhatsNew"), null, v -> open(AboutActivity.class, "changelog"));
                // Telling the app something, and asking it whether it is current, belong under
                // Help, which is where a person looks when something is wrong.
                Ui.item(c, col, s(R.string.menu_report_bug), null, v -> openReport("bug"));
                Ui.item(c, col, s(R.string.menu_send_feedback), null, v -> openReport("feedback"));
                Ui.item(c, col, s(R.string.menu_check_updates), null, v -> open(UpdateActivity.class));
                Ui.item(c, col, t("menuLicense"), null, v -> open(AboutActivity.class, "license"));
                Ui.item(c, col, t("menuWelcome"), null, v -> open(WelcomeActivity.class));
                Ui.item(c, col, t("menuAbout"), null, v -> open(AboutActivity.class));
                fillMenu(col, "help");
                break;
            case "exit":
                col = h.page(t("exitTitle"));
                Ui.text(c, col, t("exitQuestion"));
                Ui.item(c, col, t("exitExit"), s(R.string.hint_exit), v -> {
                    h.closeAll();
                    NvidiatorService sv = NvidiatorService.get();
                    if (sv != null) sv.exitScreenReader(false);
                });
                Ui.item(c, col, s(R.string.exit_to_talkback),
                        s(NvidiatorService.hasSecureSettings(c) ? R.string.hint_exit_talkback : R.string.hint_exit_talkback_no_perm), v -> {
                    h.closeAll();
                    NvidiatorService sv = NvidiatorService.get();
                    if (sv != null) sv.exitScreenReader(true);
                });
                Ui.item(c, col, t("exitRestart"), s(R.string.hint_restart), v -> {
                    h.closeAll();
                    NvidiatorService sv = NvidiatorService.get();
                    if (sv != null) sv.restartNvda();
                });
                Ui.button(c, col, t("cancel"), v -> h.back());
                break;
            default:
                // NVDA's menu, in NVDA's order: Preferences, Tools, Help, then the
                // configuration entries, then Exit.
                col = h.page(s(R.string.menu_title));
                Ui.text(c, col, s(R.string.menu_intro));
                NvidiatorService svc = NvidiatorService.get();
                boolean coreModeNow = (svc != null && svc.isInCoreMode()) || NvdaPy.frozen() || !NvdaPy.ready();
                if (coreModeNow) {
                    Ui.item(c, col, s(R.string.recovery_title),
                            s(R.string.recovery_menu_hint), v -> open(RecoveryActivity.class));
                }
                Ui.item(c, col, t("menuPreferences"), null, v -> h.sub("preferences", null, null));
                Ui.item(c, col, t("menuTools"), null, v -> h.sub("tools", null, null));
                Ui.item(c, col, t("menuHelp"), null, v -> h.sub("help", null, null));
                Ui.item(c, col, t("menuResetConfig"), s(R.string.hint_reset_config), v -> {
                    String engine = Prefs.s(c, Prefs.ENGINE, "");
                    Prefs.get(c).edit().clear().putInt("starts", 3).putString(Prefs.ENGINE, engine).apply();
                    NvidiatorService sv = NvidiatorService.get();
                    if (sv != null) sv.reloadSettings();
                    Ui.speak(s(R.string.config_reset));
                    h.closeAll();
                });
                Ui.item(c, col, t("menuSaveConfig"), s(R.string.hint_save_config), v -> {
                    Ui.speak(s(R.string.config_saved));
                    h.closeAll();
                });
                Ui.item(c, col, t("menuExit"), s(R.string.hint_exit_menu), v -> h.sub("exit", null, null));
                break;
        }
    }

    /** Adds the rows of one of NVDA's menus (as the Python side holds it) below col. */
    private void fillMenu(LinearLayout col, String which) {
        LinearLayout holder = new LinearLayout(c);
        holder.setOrientation(LinearLayout.VERTICAL);
        col.addView(holder);
        new Thread(() -> {
            NvdaPy.ensure(c);
            JSONArray rows = new JSONArray();
            try {
                rows = new JSONArray(NvdaPy.menuTree(which));
            } catch (Throwable ignored) {
            }
            final JSONArray r = rows;
            h.ui(() -> {
                if (h.gone()) return;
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
                b = Ui.item(c, col, label, null, v -> h.sub("submenu", label, json));
                b.setContentDescription(label + ", " + s(R.string.menu_submenu));
            } else if (!action.isEmpty()) {
                Ui.item(c, col, label, null, v -> runAction(action));
            } else {
                String desc = label;
                if ("check".equals(kind)) {
                    desc += ", " + s(m.optBoolean("checked") ? R.string.menu_checked : R.string.menu_not_checked);
                }
                b = Ui.item(c, col, label, null, v -> runToolsMenuItem(id));
                b.setContentDescription(desc);
                if (!m.optBoolean("enabled", true)) b.setEnabled(false);
            }
        }
    }

    /** NVDA's own menu entries, opened natively. */
    private void runAction(String action) {
        switch (action) {
            case "viewLog": open(LogViewerActivity.class); break;
            case "speechViewer": open(SpeechViewerActivity.class); break;
            case "addonStore": open(AddonStoreActivity.class); break;
            case "pythonConsole": open(PythonConsoleActivity.class); break;
            case "settings": open(SettingsActivity.class); break;
            case "speechDict": open(SettingsActivity.class); break;
            case "inputGestures": open(InputGesturesActivity.class); break;
            default: break;
        }
    }

    private void runToolsMenuItem(int id) {
        // NVDA closes its menu when an entry is chosen, then runs the entry.
        h.closeAll();
        new Thread(() -> {
            try {
                JSONObject r = new JSONObject(NvdaPy.runToolsMenuItem(id));
                if (!r.optBoolean("ok")) {
                    final String err = r.optString("error", "");
                    if (!err.isEmpty()) Ui.speak(err);
                }
            } catch (Throwable ignored) {
            }
        }).start();
    }
}
