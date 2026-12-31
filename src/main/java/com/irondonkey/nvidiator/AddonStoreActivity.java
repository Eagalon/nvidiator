// Nvidiator Android: NVDA's Add-on Store (gui/addonStoreGui), for installed add-ons and
// "Install from external source". Titles, buttons, statuses and prompts use NVDA's own wording
// and translations. Add-ons come from the online catalogue (OnlineAddonsActivity) or from .nvda-addon files.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.util.Log;
import android.widget.LinearLayout;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;

public class AddonStoreActivity extends Activity {
    private static final int PICK = 41;
    private LinearLayout list;
    private boolean changed = false;

    private String t(String k) { return UiText.get(this, k); }

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        LinearLayout col = Ui.page(this, t("addonStoreTitle"));
        Ui.text(this, col, getString(R.string.addon_not_supported));
        Ui.button(this, col, getString(R.string.addon_browse_online), v -> startActivity(new Intent(this, OnlineAddonsActivity.class)));
        Ui.button(this, col, t("installExternal"), v -> chooseFile());
        Ui.button(this, col, getString(R.string.addon_bundled), v -> showLibrary());
        Ui.heading(this, col, t("installedAddons"), 20);
        list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        col.addView(list);
        Ui.button(this, col, t("close"), v -> finish());
        list.post(this::fillAsync);
        if (Prefs.b(this, Prefs.ADDON_WARNING, true)) {
            new AlertDialog.Builder(this)
                    .setTitle(t("addonWarningTitle"))
                    .setMessage(t("addonWarning"))
                    .setPositiveButton(t("ok"), (d, w) -> Prefs.put(this, Prefs.ADDON_WARNING, false))
                    .setCancelable(false)
                    .show();
        }
    }

    private void fillAsync() {
        new Thread(() -> {
            NvdaPy.ensure(this);
            JSONArray a = Addons.list();
            if (a.length() == 0 && !Addons.started()) {
                try { NvdaPy.module("addonHandler").callAttr("scanOnly", Addons.dir(this).getAbsolutePath()); } catch (Throwable ignored) {}
                a = Addons.list();
            }
            JSONArray fa = a;
            runOnUiThread(() -> fill(fa));
        }).start();
    }

    private String statusText(JSONObject o) {
        String s = o.optString("status");
        if ("failed".equals(s)) return t("statusDisabled") + ". " + o.optString("failure");
        if ("disabled".equals(s)) return o.optBoolean("running") ? t("statusDisablePending") : t("statusDisabled");
        return o.optBoolean("running") || !Addons.started() ? t("statusEnabled") : t("statusEnablePending");
    }

    private void fill(JSONArray a) {
        list.removeAllViews();
        if (a.length() == 0) { Ui.text(this, list, getString(R.string.addon_none)); return; }
        for (int i = 0; i < a.length(); i++) {
            JSONObject o = a.optJSONObject(i);
            if (o == null) continue;
            String name = o.optString("name");
            String summary = o.optString("summary", name);
            Ui.heading(this, list, summary + " " + o.optString("version"), 18);
            Ui.text(this, list, statusText(o));
            if (!o.optString("author").isEmpty()) Ui.text(this, list, o.optString("author"));
            if (!o.optString("description").isEmpty()) Ui.text(this, list, o.optString("description"));
            JSONArray partial = o.optJSONArray("unsupported");
            if (partial != null && partial.length() > 0) {
                StringBuilder names = new StringBuilder();
                for (int k = 0; k < partial.length(); k++) names.append(k > 0 ? ", " : "").append(partial.optString(k));
                Ui.text(this, list, getString(R.string.addon_partial, names.toString()));
            }
            boolean disabled = "disabled".equals(o.optString("status")) || "failed".equals(o.optString("status"));
            Ui.button(this, list, disabled ? t("addonEnable") : t("addonDisable"), v -> {
                new Thread(() -> { Addons.setEnabled(name, disabled); changed = true; runOnUiThread(this::fillAsync); }).start();
            }).setContentDescription((disabled ? t("addonEnable") : t("addonDisable")) + ", " + summary);
            Ui.button(this, list, getString(R.string.addon_help), v -> openAddonHelp(name, summary))
                    .setContentDescription(getString(R.string.addon_help) + ", " + summary);
                        Ui.button(this, list, t("addonRemove"), v -> new AlertDialog.Builder(this)
                    .setTitle(t("removeTitle"))
                    .setMessage(t("removeQuestion").replace("{addon}", summary))
                    .setPositiveButton(R.string.addonstore_remove, (d, w) -> doRemove(name, summary, false))
                    .setNeutralButton(R.string.addonstore_remove_with_settings, (d, w) -> doRemove(name, summary, true))
                    .setNegativeButton(t("no"), null)
                    .show()).setContentDescription(t("addonRemove") + ", " + summary);
        }
    }

    /** Removes the add-on, then says in simple words what happened and refreshes the list. */
    private void doRemove(String name, String summary, boolean deleteSettings) {
        Ui.speak(getString(R.string.addonstore_removing_fmt, summary));
        new Thread(() -> {
            String err = Addons.remove(name, deleteSettings);
            changed = true;
            runOnUiThread(() -> {
                String msg = err.isEmpty() ? getString(R.string.addon_removed_fmt, summary)
                        : getString(R.string.addon_remove_failed_fmt, summary, err);
                Ui.speak(msg);
                android.widget.Toast.makeText(this, msg, android.widget.Toast.LENGTH_LONG).show();
                fillAsync();
            });
        }).start();
    }

    private void chooseFile() {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        i.addCategory(Intent.CATEGORY_OPENABLE);
        i.setType("*/*");
        i.putExtra(Intent.EXTRA_TITLE, t("chooseAddonFile"));
        try { startActivityForResult(i, PICK); }
        catch (Exception e) { Sounds.play("error"); }
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (req != PICK || res != RESULT_OK || data == null || data.getData() == null) return;
        Uri uri = data.getData();
        new Thread(() -> {
            File f = new File(getCacheDir(), "incoming.nvda-addon");
            String shown = uri.getLastPathSegment() == null ? uri.toString() : uri.getLastPathSegment();
            try (InputStream in = getContentResolver().openInputStream(uri); OutputStream out = new FileOutputStream(f)) {
                if (in == null) throw new java.io.IOException("no stream");
                byte[] buf = new byte[65536];
                int n;
                long total = 0;
                while ((n = in.read(buf)) > 0) {
                    total += n;
                    if (total > 200L * 1024 * 1024) throw new java.io.IOException("too big");
                    out.write(buf, 0, n);
                }
            } catch (Exception e) {
                runOnUiThread(() -> error(String.format(t("failedOpen"), shown)));
                return;
            }
            NvdaPy.ensure(this);
            JSONObject info;
            try { info = Addons.bundleInfo(f.getAbsolutePath()); }
            catch (Throwable e) { runOnUiThread(() -> error(String.format(t("failedOpen"), shown))); return; }
            JSONObject fi = info;
            runOnUiThread(() -> {
                String msg = t("confirmInstall").replace("{summary}", fi.optString("summary")).replace("{version}", fi.optString("version"));
                org.json.JSONArray perms = fi.optJSONArray("permissions");
                if (perms != null && perms.length() > 0) {
                    StringBuilder list = new StringBuilder();
                    for (int i = 0; i < perms.length(); i++) list.append("\n- ").append(perms.optString(i));
                    msg += getString(R.string.addon_permissions_warning, list.toString());
                }
                new AlertDialog.Builder(this)
                    .setTitle(t("installTitle"))
                    .setMessage(msg)
                    .setPositiveButton(t("yes"), (d, w) -> new Thread(() -> {
                        try {
                            Addons.install(f.getAbsolutePath());
                            changed = true;
                            runOnUiThread(() -> { fillAsync(); askRestart(); });
                        } catch (Throwable e) {
                            runOnUiThread(() -> error(String.format(t("failedInstall"), shown)));
                        } finally {
                            //noinspection ResultOfMethodCallIgnored
                            f.delete();
                        }
                    }).start())
                    .setNegativeButton(t("no"), null)
                    .show();
            });
        }).start();
    }

    // ---- The add-on library inside the app (2.2) -------------------------------------------
    // About 20 add-ons are packed in the app's assets, so they install with no internet.
    // They are the same files as in NV Access's add-on store, unchanged.

    private void showLibrary() {
        new Thread(() -> {
            try {
                String json;
                try (InputStream in = getAssets().open("addonLibrary/library.json")) {
                    java.io.ByteArrayOutputStream bo = new java.io.ByteArrayOutputStream();
                    byte[] buf = new byte[8192];
                    int n;
                    while ((n = in.read(buf)) > 0) bo.write(buf, 0, n);
                    json = bo.toString("UTF-8");
                }
                JSONArray lib = new JSONArray(json);
                NvdaPy.ensure(this);
                java.util.HashSet<String> have = new java.util.HashSet<>();
                JSONArray cur = Addons.list();
                for (int i = 0; i < cur.length(); i++) have.add(cur.getJSONObject(i).optString("name").toLowerCase());
                final java.util.ArrayList<JSONObject> items = new java.util.ArrayList<>();
                final java.util.ArrayList<String> labels = new java.util.ArrayList<>();
                for (int i = 0; i < lib.length(); i++) {
                    JSONObject o = lib.getJSONObject(i);
                    String stem = o.optString("file").replace(".nvda-addon", "").toLowerCase();
                    boolean installed = have.contains(stem) || have.contains(o.optString("name").toLowerCase());
                    items.add(o);
                    labels.add(getString(installed ? R.string.addonstore_library_row_installed_fmt
                            : R.string.addonstore_library_row_fmt, o.optString("summary"), o.optString("version")));
                }
                runOnUiThread(() -> {
                    final boolean[] checked = new boolean[items.size()];
                    new AlertDialog.Builder(this)
                            .setTitle(R.string.addonstore_inside_title)
                            .setMultiChoiceItems(labels.toArray(new String[0]), checked, (d, which, on) -> checked[which] = on)
                            .setPositiveButton(R.string.addonstore_install_chosen, (d, w) -> installFromLibrary(items, checked, false))
                            .setNeutralButton(R.string.addonstore_install_all, (d, w) -> installFromLibrary(items, checked, true))
                            .setNegativeButton(t("no"), null)
                            .show();
                });
            } catch (Throwable e) {
                runOnUiThread(() -> error(getString(R.string.addonstore_library_failed)));
            }
        }).start();
    }

    private void installFromLibrary(java.util.List<JSONObject> items, boolean[] checked, boolean all) {
        new Thread(() -> {
            int ok = 0, bad = 0;
            for (int i = 0; i < items.size(); i++) {
                if (!all && !checked[i]) continue;
                String file = items.get(i).optString("file");
                File f = new File(getCacheDir(), "library-" + file);
                try (InputStream in = getAssets().open("addonLibrary/" + file); OutputStream out = new FileOutputStream(f)) {
                    byte[] buf = new byte[65536];
                    int n;
                    while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                    out.close();
                    Addons.install(f.getAbsolutePath());
                    ok++;
                } catch (Throwable e) {
                    Log.w("AddonStore", "library install " + file, e);
                    bad++;
                } finally {
                    //noinspection ResultOfMethodCallIgnored
                    f.delete();
                }
            }
            final int fok = ok, fbad = bad;
            changed = fok > 0;
            runOnUiThread(() -> {
                fillAsync();
                if (fbad > 0) error(getString(R.string.addonstore_install_some_failed_fmt, fbad, fok));
                else if (fok > 0) askRestart();
            });
        }).start();
    }

    private void error(String msg) {
        Sounds.play("error");
        new AlertDialog.Builder(this).setTitle(t("error")).setMessage(msg).setPositiveButton(t("ok"), null).show();
    }

    private void askRestart() {
        new AlertDialog.Builder(this)
                .setTitle(t("restartTitle"))
                .setMessage(t("restartQuestion"))
                .setPositiveButton(t("yes"), (d, w) -> { changed = false; NvidiatorService.restartAddons(); })
                .setNegativeButton(t("no"), null)
                .show();
    }

    @Override
    public void onBackPressed() {
        if (changed && NvidiatorService.get() != null) { askRestartThenFinish(); return; }
        super.onBackPressed();
    }

    private void askRestartThenFinish() {
        new AlertDialog.Builder(this)
                .setTitle(t("restartTitle"))
                .setMessage(t("restartQuestion"))
                .setPositiveButton(t("yes"), (d, w) -> { changed = false; NvidiatorService.restartAddons(); finish(); })
                .setNegativeButton(t("no"), (d, w) -> { changed = false; finish(); })
                .show();
    }

    private void openAddonHelp(String name, String summary) {
        new Thread(() -> {
            try {
                NvdaPy.ensure(this);
                String res = NvdaPy.module("addonHandler").callAttr("addonHelpJson", name).toString();
                org.json.JSONObject jo = new org.json.JSONObject(res);
                String content = jo.optString("content", "");
                boolean isHtml = jo.optBoolean("isHtml", false);
                runOnUiThread(() -> {
                    if (content.isEmpty()) {
                        Ui.speak(getString(R.string.addonstore_no_help_fmt, summary));
                        android.widget.Toast.makeText(this, getString(R.string.addonstore_no_help_fmt, summary), android.widget.Toast.LENGTH_SHORT).show();
                    } else {
                        MarkdownHelpActivity.open(this, getString(R.string.addon_help_title_fmt, summary), content, isHtml);
                    }
                });
            } catch (Throwable t) {
                runOnUiThread(() -> Ui.speak(getString(R.string.addonstore_help_failed_fmt, summary)));
            }
        }).start();
    }

}
