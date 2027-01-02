// Nvidiator Android: browse and install add-ons from NV Access's online Add-on Store catalogue,
// the same list NVDA's own Add-on Store shows. All network work happens in Python
// (nvidiator/storeClient.py); this screen only shows the list. A download is checked against the
// catalogue's SHA-256 before it is offered for install, and install still asks first.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.app.Activity;
import android.app.AlertDialog;
import android.os.Bundle;
import android.text.InputType;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

import com.chaquo.python.PyObject;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.Locale;

public class OnlineAddonsActivity extends Activity {
    private static final int PAGE = 40;

    private LinearLayout list;
    private TextView status;
    private EditText search;
    private android.widget.Button moreButton;
    // NVDA's Add-on Store filters: channel, category and sort order, plus its
    // "Include incompatible add-ons" switch.
    private static final String[] CHANNELS = {"stable", "beta", "dev", "all"};
    private static final int[] CHANNEL_LABELS = {R.string.online_channel_stable, R.string.online_channel_beta,
            R.string.online_channel_dev, R.string.online_channel_all};
    private static final String[] SORTS = {"name", "newest", "oldest", "publisher"};
    private static final int[] SORT_LABELS = {R.string.online_sort_name, R.string.online_sort_newest,
            R.string.online_sort_oldest, R.string.online_sort_publisher};
    private int channelIdx = 0, sortIdx = 0;
    private String category = "";
    private String categoryLabel = "";
    private boolean includeIncompatible = true;
    private android.widget.Button channelButton, categoryButton, sortButton;
    private android.widget.CheckBox incompatibleBox;
    private boolean loaded = false;
    private int shown = 0, total = 0;
    private String query = "";
    private boolean busy = false;

    private String t(String k) { return UiText.get(this, k); }

    private static PyObject store() { return NvdaPy.module("nvidiator.storeClient"); }

    private static PyObject analysis() { return NvdaPy.module("nvidiator.addonAnalysis"); }

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        LinearLayout col = Ui.page(this, getString(R.string.online_title));
        Ui.text(this, col, getString(R.string.online_intro));
        Ui.text(this, col, getString(R.string.online_android_note));

        status = Ui.text(this, col, getString(R.string.online_loading));
        status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);

        search = new EditText(this);
        search.setHint(getString(R.string.online_search_hint));
        search.setContentDescription(getString(R.string.online_search_hint));
        search.setSingleLine(true);
        search.setInputType(InputType.TYPE_CLASS_TEXT);
        search.setImeOptions(EditorInfo.IME_ACTION_SEARCH);
        search.setTextColor(Ui.FG);
        search.setHintTextColor(Ui.DIM);
        search.setTextSize(18);
        search.setOnEditorActionListener((v, actionId, ev) -> { runSearch(); return true; });
        col.addView(search);

        Ui.button(this, col, getString(R.string.online_search), v -> runSearch());
        channelButton = Ui.button(this, col, "", v -> chooseChannel());
        categoryButton = Ui.button(this, col, "", v -> chooseCategory());
        sortButton = Ui.button(this, col, "", v -> chooseSort());
        incompatibleBox = new android.widget.CheckBox(this);
        incompatibleBox.setText(getString(R.string.online_include_incompatible));
        incompatibleBox.setTextColor(Ui.FG);
        incompatibleBox.setTextSize(18);
        incompatibleBox.setChecked(includeIncompatible);
        incompatibleBox.setOnCheckedChangeListener((v, on) -> { includeIncompatible = on; runSearch(); });
        col.addView(incompatibleBox);
        if (categoryLabel.isEmpty()) categoryLabel = getString(R.string.online_all_categories);
        updateFilterLabels();
        Ui.button(this, col, getString(R.string.online_refresh), v -> load(true));
        Ui.button(this, col, getString(R.string.online_updates), v -> checkUpdates());

        Ui.heading(this, col, getString(R.string.online_results), 20);
        list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        col.addView(list);
        moreButton = Ui.button(this, col, getString(R.string.online_more), v -> showMore());
        moreButton.setVisibility(View.GONE);
        Ui.button(this, col, t("close"), v -> finish());

        if (Prefs.b(this, Prefs.ADDON_WARNING, true)) {
            new AlertDialog.Builder(this)
                    .setTitle(t("addonWarningTitle"))
                    .setMessage(t("addonWarning"))
                    .setPositiveButton(t("ok"), (d, w) -> Prefs.put(this, Prefs.ADDON_WARNING, false))
                    .setCancelable(false)
                    .show();
        }
        load(false);
    }

    private void updateFilterLabels() {
        channelButton.setText(getString(R.string.online_channel_button, getString(CHANNEL_LABELS[channelIdx])));
        categoryButton.setText(getString(R.string.online_category_button, categoryLabel));
        sortButton.setText(getString(R.string.online_sort_button, getString(SORT_LABELS[sortIdx])));
    }

    private String[] channelLabels() {
        String[] out = new String[CHANNEL_LABELS.length];
        for (int i = 0; i < out.length; i++) out[i] = getString(CHANNEL_LABELS[i]);
        return out;
    }

    private String[] sortLabels() {
        String[] out = new String[SORT_LABELS.length];
        for (int i = 0; i < out.length; i++) out[i] = getString(SORT_LABELS[i]);
        return out;
    }

    private void chooseChannel() {
        new AlertDialog.Builder(this).setTitle(getString(R.string.online_filter_channel))
                .setSingleChoiceItems(channelLabels(), channelIdx, (d, w) -> {
                    channelIdx = w; updateFilterLabels(); d.dismiss(); runSearch();
                }).setNegativeButton(t("cancel"), null).show();
    }

    private void chooseSort() {
        new AlertDialog.Builder(this).setTitle(getString(R.string.online_filter_sort))
                .setSingleChoiceItems(sortLabels(), sortIdx, (d, w) -> {
                    sortIdx = w; updateFilterLabels(); d.dismiss(); runSearch();
                }).setNegativeButton(t("cancel"), null).show();
    }

    /** The category list, with how many add-ons each holds, built by the Python side because
     *  the catalogue it comes from lives there. */
    private void chooseCategory() {
        if (!loaded) { load(false); return; }
        new Thread(() -> {
            JSONArray cats;
            try { cats = new JSONArray(store().callAttr("categoriesJson").toString()); }
            catch (Throwable e) { cats = new JSONArray(); }
            final JSONArray c = cats;
            runOnUiThread(() -> {
                final String[] keys = new String[c.length() + 1];
                final String[] labels = new String[c.length() + 1];
                final String[] plain = new String[c.length() + 1];
                keys[0] = ""; labels[0] = getString(R.string.online_all_categories); plain[0] = labels[0];
                int checked = 0;
                for (int i = 0; i < c.length(); i++) {
                    JSONObject o = c.optJSONObject(i);
                    keys[i + 1] = o.optString("key");
                    plain[i + 1] = o.optString("label");
                    labels[i + 1] = plain[i + 1] + " (" + o.optInt("count") + ")";
                    if (keys[i + 1].equals(category)) checked = i + 1;
                }
                new AlertDialog.Builder(this).setTitle(getString(R.string.online_filter_category))
                        .setSingleChoiceItems(labels, checked, (d, w) -> {
                            category = keys[w]; categoryLabel = plain[w];
                            updateFilterLabels(); d.dismiss(); runSearch();
                        }).setNegativeButton(t("cancel"), null).show();
            });
        }).start();
    }

    private void say(String text) {
        status.setText(text);
        Ui.speak(text);
    }

    /** Loads the catalogue (from the saved copy if it is fresh) and shows the first page. */
    /** Asks the store which installed add-ons have a newer version, and lists them; tapping
     * one downloads and installs the update. */
    private void checkUpdates() {
        if (busy) return;
        busy = true;
        say(getString(R.string.online_updates_checking));
        new Thread(() -> {
            String json = "[]";
            try {
                NvdaPy.ensure(this);
                Locale l = Locale.getDefault();
                String lang = l.getCountry().isEmpty() ? l.getLanguage() : l.getLanguage() + "_" + l.getCountry();
                File cache = new File(getCacheDir(), "addonStore");
                json = NvdaPy.addonUpdates(cache.getAbsolutePath(), lang);
            } catch (Throwable ignored) {
            }
            JSONArray ups;
            try {
                ups = new JSONArray(json);
            } catch (Throwable ignored) {
                ups = new JSONArray();
            }
            final JSONArray found = ups;
            runOnUiThread(() -> {
                busy = false;
                status.setText("");
                list.removeAllViews();
                if (found.length() == 0) {
                    say(getString(R.string.online_updates_none));
                    return;
                }
                say(getString(R.string.online_updates_found));
                Ui.heading(this, list, getString(R.string.online_updates_found), 20);
                for (int i = 0; i < found.length(); i++) {
                    JSONObject u = found.optJSONObject(i);
                    if (u == null) continue;
                    final String label = u.optString("name") + " " + u.optString("installedVersion")
                            + " -> " + u.optString("newVersion");
                    final String id = u.optString("addonId");
                    final String channel = u.optString("channel", "stable");
                    final String nm = u.optString("name");
                    final String ver = u.optString("newVersion");
                    Ui.item(this, list, label, null, v -> askUpdate(id, channel, label, nm, ver))
                            .setContentDescription(label + ", " + getString(R.string.online_update_tap));
                }
            });
        }).start();
    }

    /** The update prompt: Update now, Later, or Don't show again (this version, or always). */
    private void askUpdate(String id, String channel, String label, String name, String version) {
        final String[] items = {getString(R.string.update_now), getString(R.string.update_later),
                getString(R.string.update_never_version), getString(R.string.update_never_always_fmt, name)};
        new android.app.AlertDialog.Builder(this)
                .setTitle(getString(R.string.update_title_fmt, name))
                .setMessage(label)
                .setItems(items, (d, which) -> {
                    if (which == 0) { runUpdate(id, channel, label); return; }
                    if (which == 1) { say(getString(R.string.update_later_said)); return; }
                    final boolean forever = which == 3;
                    new Thread(() -> {
                        try {
                            NvdaPy.ensure(this);
                            NvdaPy.ignoreAddonUpdate(new File(getCacheDir(), "addonStore").getAbsolutePath(), name, version, forever);
                        } catch (Throwable ignored) { }
                        runOnUiThread(() -> { say(forever ? getString(R.string.update_never_said_fmt, name) : getString(R.string.update_never_version_said_fmt, name)); checkUpdates(); });
                    }).start();
                })
                .show();
    }

    private void runUpdate(String id, String channel, String label) {
        if (busy) return;
        busy = true;
        say(getString(R.string.downloading_fmt, label));
        new Thread(() -> {
            String json = "";
            try {
                NvdaPy.ensure(this);
                File cache = new File(getCacheDir(), "addonStore");
                json = NvdaPy.updateAddon(id, channel, cache.getAbsolutePath());
            } catch (Throwable ignored) {
            }
            boolean ok = false;
            String err = "";
            try {
                JSONObject r = new JSONObject(json);
                ok = r.optBoolean("ok");
                err = r.optString("error");
            } catch (Throwable ignored) {
            }
            final boolean done = ok;
            String detail = "";
            try { detail = new JSONObject(json).optString("message"); } catch (Throwable ignored) { }
            final String msg = done ? (detail.isEmpty() ? getString(R.string.online_update_done, label) : detail)
                    : getString(R.string.online_update_failed, err.isEmpty() ? label : err);
            runOnUiThread(() -> {
                busy = false;
                say(msg);
                android.widget.Toast.makeText(this, msg, android.widget.Toast.LENGTH_LONG).show();
                if (done) checkUpdates();
            });
        }).start();
    }

    /**
     * Copies the catalogue that shipped inside the APK into the cache, once, and returns it. The
     * store uses it only when there is no saved copy and no network, which is a first run on a
     * phone with no connection: without it the person met an empty list and nothing else. The file
     * may not exist (a developer build that skipped the generator), and then the store behaves as
     * it did before, so this never fails the screen.
     */
    private File bundledCatalogue(File cache, String lang) {
        File out = new File(cache, "snapshot-" + lang + ".json");
        if (out.isFile() && out.length() > 0) return out;
        for (String name : new String[]{"addonStore/catalogue-" + lang + ".json", "addonStore/catalogue-en.json"}) {
            File tmp = new File(cache, "snapshot.tmp");
            try (InputStream in = getAssets().open(name); OutputStream os = new FileOutputStream(tmp)) {
                byte[] buf = new byte[65536];
                int n;
                while ((n = in.read(buf)) > 0) os.write(buf, 0, n);
                os.close();
                if (!tmp.renameTo(out)) return tmp;
                return out;
            } catch (Throwable ignored) {
                // No snapshot in this build: the store falls back to the network alone.
            }
        }
        return out;
    }

    private void load(boolean force) {        if (busy) return;
        busy = true;
        say(getString(R.string.online_loading));
        new Thread(() -> {
            String json;
            try {
                NvdaPy.ensure(this);
                Locale l = Locale.getDefault();
                String lang = l.getCountry().isEmpty() ? l.getLanguage() : l.getLanguage() + "_" + l.getCountry();
                File cache = new File(getCacheDir(), "addonStore");
                json = store().callAttr("loadCatalogueJson", cache.getAbsolutePath(), lang, force,
                        bundledCatalogue(cache, lang).getAbsolutePath()).toString();
            } catch (Throwable e) {
                json = "{\"error\":\"" + getString(R.string.online_failed_start) + "\"}";
            }
            try {
                JSONObject o = new JSONObject(json);
                String err = o.optString("error", "");
                String source = o.optString("source", "");
                runOnUiThread(() -> {
                    busy = false;
                    if (!err.isEmpty()) { loaded = false; say(err); return; }
                    loaded = true;
                    runSearch();
                    if ("old cache".equals(source)) say(getString(R.string.online_old_copy));
                    else if ("bundled".equals(source)) say(getString(R.string.online_bundled_copy));
                });
            } catch (Exception e) {
                runOnUiThread(() -> { busy = false; say(getString(R.string.online_failed_start)); });
            }
        }).start();
    }

    private void runSearch() {
        if (!loaded) { load(false); return; }
        query = search.getText().toString().trim();
        shown = 0;
        list.removeAllViews();
        fetchPage();
    }

    private void showMore() { fetchPage(); }

    private void fetchPage() {
        final int offset = shown;
        final String q = query;
        final String ch = CHANNELS[channelIdx], cat = category, sort = SORTS[sortIdx];
        final boolean inc = includeIncompatible;
        // The channel argument below decides stable/beta/dev/all; "pre" is the older switch and
        // is only honoured by search() when no channel is given.
        final boolean pre = false;
        new Thread(() -> {
            try {
                JSONObject r = new JSONObject(store().callAttr("search", q, pre, offset, PAGE, ch, cat, sort, inc).toString());
                JSONArray items = r.optJSONArray("items");
                int tot = r.optInt("total");
                // The "suggested" list comes from Python too, so it is fetched here with the page
                // rather than on the screen thread. It was the one call into Python this screen made
                // on the UI thread, and a Python call on the UI thread is a frozen reader: a phone
                // that has stopped talking until it returns.
                JSONArray suggested = null;
                if (offset == 0 && q.isEmpty() && category.isEmpty() && channelIdx == 0 && sortIdx == 0) {
                    try {
                        JSONObject sg = new JSONObject(store().callAttr("suggested").toString());
                        suggested = sg.optJSONArray("items");
                    } catch (Throwable ignored) { }
                }
                final JSONArray sg = suggested;
                runOnUiThread(() -> addItems(items, tot, offset, sg));
            } catch (Throwable e) {
                runOnUiThread(() -> say(getString(R.string.online_failed_start)));
            }
        }).start();
    }

    private void addItems(JSONArray items, int tot, int offset, JSONArray suggested) {
        if (offset != shown) return; // a newer search replaced this one
        total = tot;
        if (offset == 0 && query.isEmpty() && category.isEmpty() && channelIdx == 0 && sortIdx == 0) {
            // "Suggested" comes first, then "All add-ons". The list arrived with the page, off the
            // screen thread; nothing here calls into Python.
            if (suggested != null && suggested.length() > 0) {
                Ui.heading(this, list, getString(R.string.online_suggested), 20);
                for (int i = 0; i < suggested.length(); i++) {
                    JSONObject o = suggested.optJSONObject(i);
                    if (o != null) addItem(o);
                }
            }
            Ui.heading(this, list, getString(R.string.online_all), 20);
        }
        if (items != null) {
            for (int i = 0; i < items.length(); i++) {
                JSONObject o = items.optJSONObject(i);
                if (o != null) addItem(o);
            }
            shown += items.length();
        }
        moreButton.setVisibility(shown < total ? View.VISIBLE : View.GONE);
        if (offset == 0) say(total == 0 ? getString(R.string.online_none) : getString(R.string.online_count, total));
    }

    private void addItem(JSONObject o) {
        final String id = o.optString("id");
        final String name = o.optString("name", id);
        final String channel = o.optString("channel", "stable");
        Ui.heading(this, list, getString(R.string.online_item_heading_fmt, name, o.optString("version")), 18);
        String who = o.optString("publisher");
        if (!"stable".equals(channel)) who = (who.isEmpty() ? "" : who + ". ") + getString(R.string.online_channel, channel);
        if (!who.isEmpty()) Ui.text(this, list, who);
        String desc = o.optString("description");
        if (desc.length() > 240) desc = desc.substring(0, 240).trim() + "\u2026";
        if (!desc.isEmpty()) Ui.text(this, list, desc);
        long when = o.optLong("submitted");
        if (when > 0) {
            Ui.text(this, list, getString(R.string.online_published,
                    java.text.DateFormat.getDateInstance(java.text.DateFormat.LONG).format(new java.util.Date(when))));
        }
        if (!o.optBoolean("compatible", true)) {
            Ui.text(this, list, getString(R.string.online_incompatible, o.optString("minNVDA"), o.optString("lastTested")));
        }
        String support = o.optString("support");
        if ("full".equals(support)) Ui.text(this, list, getString(R.string.online_works));
        else if ("partial".equals(support)) Ui.text(this, list, getString(R.string.online_works_partial));
        final String extUrl = o.optString("externalUrl", "");
        if (!extUrl.isEmpty()) {
            String site = getString(R.string.online_download_site);
            Ui.button(this, list, site, v -> {
                say(getString(R.string.online_opening_site, name));
                try {
                    startActivity(new android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(extUrl)));
                } catch (Throwable ignored) {}
            }).setContentDescription(site + ", " + name);
        } else {
            Ui.button(this, list, getString(R.string.online_install), v -> install(id, channel, name))
                    .setContentDescription(getString(R.string.online_install) + ", " + name);
        }
    }

    /** Download, check, ask, install. Python runs on a worker thread, dialogs on the main thread. */
    private void install(String id, String channel, String name) {
        if (busy) return;
        busy = true;
        say(getString(R.string.online_downloading, name));
        new Thread(() -> {
            File dir = new File(getCacheDir(), "addonDownloads");
            String path = null, err = null;
            try {
                NvdaPy.ensure(this);
                JSONObject r = new JSONObject(store().callAttr("downloadJson", id, channel, dir.getAbsolutePath()).toString());
                path = r.optString("path", "");
                err = r.optString("error", "");
            } catch (Throwable e) {
                err = getString(R.string.online_failed_download);
            }
            if (path == null || path.isEmpty()) {
                final String m = (err == null || err.isEmpty()) ? getString(R.string.online_failed_download) : err;
                runOnUiThread(() -> { busy = false; say(m); error(m); });
                return;
            }
            final String file = path;
            JSONObject info;
            try { info = Addons.bundleInfo(file); }
            catch (Throwable e) {
                runOnUiThread(() -> { busy = false; error(String.format(t("failedOpen"), name)); });
                //noinspection ResultOfMethodCallIgnored
                new File(file).delete();
                return;
            }
            final JSONObject fi = info;
            // Check this exact package against the modules Nvidiator has: a newer version can need
            // something the store's list did not know about. Modules it lacks become stand-ins, so
            // nothing is refused - the note says what will not do anything.
            String noteText = "";
            try {
                JSONObject an = new JSONObject(analysis().callAttr("analyseJson", file).toString());
                String support = an.optString("support");
                if ("partial".equals(support) || "unsupported".equals(support)) {
                    noteText = "\n\n" + getString(R.string.online_works_partial);
                    String reason = an.optString("reason", "");
                    if (!reason.isEmpty()) noteText += "\n" + reason;
                }
            } catch (Throwable ignored) {
                // If the check itself fails, the confirmation still asks first; the loader has the last word.
            }
            final String note = noteText;
            runOnUiThread(() -> {
                busy = false;
                status.setText("");
                new AlertDialog.Builder(this)
                        .setTitle(t("installTitle"))
                        .setMessage(t("confirmInstall").replace("{summary}", fi.optString("summary")).replace("{version}", fi.optString("version")) + note)
                        .setPositiveButton(t("yes"), (d, w) -> new Thread(() -> {
                            try {
                                Addons.install(file);
                                runOnUiThread(this::askRestart);
                            } catch (Throwable e) {
                                runOnUiThread(() -> error(String.format(t("failedInstall"), name)));
                            } finally {
                                //noinspection ResultOfMethodCallIgnored
                                new File(file).delete();
                            }
                        }).start())
                        .setNegativeButton(t("no"), (d, w) -> {
                            //noinspection ResultOfMethodCallIgnored
                            new File(file).delete();
                        })
                        .show();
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
                .setPositiveButton(t("yes"), (d, w) -> NvidiatorService.restartAddons())
                .setNegativeButton(t("no"), null)
                .show();
    }
}
