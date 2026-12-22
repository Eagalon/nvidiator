// Nvidiator Android: the confirmation an add-on package gets before it is installed.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
//
// This is the screen both routes open, the "open with" one and the NVDA folder one, so an
// add-on never runs inside this process without the user seeing its summary, version and
// permissions first.
package com.irondonkey.nvidiator;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.os.Bundle;
import android.provider.OpenableColumns;

import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.Locale;

/**
 * Opens when the user picks NVDA in "Open with" (or Share) for a .nvda-addon file.
 * The file is copied to the cache, checked, and installed after a simple question.
 * Updates and errors are told in plain words.
 */
public class InstallAddonActivity extends Activity {
    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        handle(getIntent());
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        setIntent(i);
        handle(i);
    }

    private Uri uriOf(Intent i) {
        if (i == null) return null;
        if (Intent.ACTION_SEND.equals(i.getAction())) {
            Object o = i.getParcelableExtra(Intent.EXTRA_STREAM);
            return o instanceof Uri ? (Uri) o : null;
        }
        return i.getData();
    }

    private String displayName(Uri uri) {
        String name = null;
        if ("content".equals(uri.getScheme())) {
            try (Cursor c = getContentResolver().query(uri, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) {
                if (c != null && c.moveToFirst()) name = c.getString(0);
            } catch (Throwable ignored) { }
        }
        if (name == null) name = uri.getLastPathSegment();
        return name == null ? "add-on" : name;
    }

    private void handle(Intent i) {
        final Uri uri = uriOf(i);
        if (uri == null) { message(getString(R.string.addon_install_cantread), true); return; }
        final String shown = displayName(uri);
        new Thread(() -> {
            File f = new File(getCacheDir(), "incoming.nvda-addon");
            try (InputStream in = getContentResolver().openInputStream(uri);
                 OutputStream out = new FileOutputStream(f)) {
                if (in == null) throw new java.io.IOException("no stream");
                byte[] buf = new byte[65536];
                int n;
                long total = 0;
                while ((n = in.read(buf)) > 0) {
                    total += n;
                    if (total > 300L * 1024 * 1024) throw new java.io.IOException("too big");
                    out.write(buf, 0, n);
                }
            } catch (Throwable e) {
                runOnUiThread(() -> message(getString(R.string.addon_install_cantread), true));
                return;
            }
            JSONObject info;
            try {
                NvdaPy.ensure(this);
                info = Addons.bundleInfo(f.getAbsolutePath());
            } catch (Throwable e) {
                // Not a zip, or no manifest.ini: say so plainly, whatever its name was.
                runOnUiThread(() -> message(getString(R.string.addon_install_notaddon) + " (" + shown + ")", true));
                return;
            }
            final JSONObject fi = info;
            runOnUiThread(() -> confirm(f, fi, shown));
        }).start();
    }

    private void confirm(File f, JSONObject info, String shown) {
        String summary = info.optString("summary", info.optString("name", shown));
        String version = info.optString("version", "");
        String installed = info.isNull("installedVersion") ? null : info.optString("installedVersion", "");
        String msg;
        if (installed == null) msg = getString(R.string.addon_install_new, summary, version);
        else if (installed.equals(version)) msg = getString(R.string.addon_install_same, summary, version);
        else msg = getString(R.string.addon_install_update, summary, version, installed);
        org.json.JSONArray perms = info.optJSONArray("permissions");
        if (perms != null && perms.length() > 0) {
            StringBuilder list = new StringBuilder();
            for (int k = 0; k < perms.length(); k++) list.append("\n- ").append(perms.optString(k));
            msg += getString(R.string.addon_permissions_warning, list.toString());
        }
        new AlertDialog.Builder(this)
                .setTitle(UiText.get(this, "installTitle"))
                .setMessage(msg)
                .setPositiveButton(UiText.get(this, "yes"), (d, w) -> install(f, summary))
                .setNegativeButton(UiText.get(this, "no"), (d, w) -> finish())
                .setOnCancelListener(d -> finish())
                .show();
    }

    private void install(File f, String summary) {
        new Thread(() -> {
            String result;
            try { result = Addons.install(f.getAbsolutePath()); }
            catch (Throwable e) { result = "error: " + (e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage()); }
            final boolean bad = result == null || result.toLowerCase(Locale.ROOT).startsWith("error");
            final String shownResult = result == null ? "" : result.replaceFirst("^error:?\\s*", "");
            //noinspection ResultOfMethodCallIgnored
            f.delete();
            if (!bad && NvidiatorService.get() != null) {
                try { NvidiatorService.restartAddons(); } catch (Throwable ignored) { }
            }
            runOnUiThread(() -> message(bad ? getString(R.string.addon_install_fail, shownResult)
                    : getString(R.string.addon_install_done, summary), true));
        }).start();
    }

    private void message(String text, boolean finishAfter) {
        new AlertDialog.Builder(this)
                .setTitle(UiText.get(this, "installTitle"))
                .setMessage(text)
                .setPositiveButton(android.R.string.ok, (d, w) -> { if (finishAfter) finish(); })
                .setOnCancelListener(d -> { if (finishAfter) finish(); })
                .show();
    }
}
