// Nvidiator Android: Check for updates, and install one without the Play Store.
// The channel is not a choice here: it comes from the version that is installed, so a beta build
// only ever sees beta, pre-release and stable builds. The APK is downloaded from the release,
// then handed to Android's own package installer.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.util.Log;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONObject;

import java.io.File;

public class UpdateActivity extends Activity {
    private static final String TAG = "NvidiatorUpdate";

    private TextView status, notes;
    private Button checkButton, installButton, skipButton;
    private JSONObject found;
    /** Where the check reads releases from. A debug build can be pointed elsewhere for a test. */
    private String feed = BuildConfig.RELEASES_API;
    /** Debug only: check and download without a tap, so an emulator run can prove the path. */
    private boolean auto = false;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        LinearLayout col = Ui.page(this, getString(R.string.update_title));
        Ui.text(this, col, getString(R.string.update_installed, BuildConfig.VERSION_NAME));
        Ui.text(this, col, getString(R.string.update_channel_line, Updater.channelName(this, Updater.channel())));
        Ui.text(this, col, getString(R.string.update_channel_note));
        status = Ui.text(this, col, "");
        notes = Ui.text(this, col, "");
        notes.setVisibility(TextView.GONE);
        checkButton = Ui.button(this, col, getString(R.string.update_check), v -> check(true));
        installButton = Ui.button(this, col, getString(R.string.update_install), v -> download());
        installButton.setVisibility(Button.GONE);
        skipButton = Ui.button(this, col, getString(R.string.update_skip), v -> skip());
        skipButton.setVisibility(Button.GONE);
        Ui.button(this, col, getString(R.string.report_cancel), v -> finish());
        if (BuildConfig.DEBUG) {
            String f = getIntent().getStringExtra("feed");
            if (f != null && !f.isEmpty()) feed = f;
            auto = getIntent().getBooleanExtra("autoupdate", false);
            if (feed.startsWith("http://")) PyNet.call("nvidiator.updateClient", "allowInsecure");
        }
        check(false);
    }

    private void check(boolean manual) {
        checkButton.setEnabled(false);
        status.setText(getString(R.string.update_checking));
        new Thread(() -> {
            JSONObject o = Updater.check(this, feed);
            Prefs.put(this, Updater.LAST_CHECK, String.valueOf(System.currentTimeMillis()));
            runOnUiThread(() -> show(o, manual));
        }).start();
    }

    private void show(JSONObject o, boolean manual) {
        checkButton.setEnabled(true);
        String error = o.optString("error", "");
        if (!error.isEmpty()) {
            status.setText(error);
            return;
        }
        if (!o.optBoolean("available", false)) {
            status.setText(getString(R.string.update_none, BuildConfig.VERSION_NAME));
            installButton.setVisibility(Button.GONE);
            skipButton.setVisibility(Button.GONE);
            notes.setVisibility(TextView.GONE);
            return;
        }
        found = o;
        String version = o.optString("version", "");
        status.setText(getString(R.string.update_available, version));
        // The marker line is what a device test reads back to prove the app offered this build.
        Log.i(TAG, "UPDATE-OFFERED: " + version + " channel=" + o.optString("channel", ""));
        String body = o.optString("notes", "").trim();
        if (o.optBoolean("debugSigned", false)) {
            body = getString(R.string.update_debug_signed) + (body.isEmpty() ? "" : "\n\n" + body);
        }
        if (body.isEmpty()) {
            notes.setVisibility(TextView.GONE);
        } else {
            notes.setText(body);
            notes.setVisibility(TextView.VISIBLE);
        }
        installButton.setVisibility(Button.VISIBLE);
        skipButton.setVisibility(Updater.dismissed(this, version) ? Button.GONE : Button.VISIBLE);
        if (manual) Ui.speak(getString(R.string.update_available, version));
        if (auto) download();
    }

    private void skip() {
        if (found == null) return;
        Updater.dismiss(this, found.optString("version", ""));
        skipButton.setVisibility(Button.GONE);
        status.setText(getString(R.string.update_skipped, found.optString("version", "")));
    }

    private void download() {
        if (found == null) return;
        String url = found.optString("url", "");
        String name = found.optString("asset", "update.apk");
        if (url.isEmpty()) {
            status.setText(getString(R.string.update_download_failed));
            return;
        }
        installButton.setEnabled(false);
        status.setText(getString(R.string.update_downloading));
        new Thread(() -> {
            String answer = PyNet.call("nvidiator.updateClient", "downloadJson",
                    url, ApkProvider.dir(this).getAbsolutePath(), name);
            runOnUiThread(() -> downloaded(answer));
        }).start();
    }

    private void downloaded(String answer) {
        installButton.setEnabled(true);
        JSONObject o;
        try {
            o = new JSONObject(answer == null ? "{}" : answer);
        } catch (Exception e) {
            o = new JSONObject();
        }
        String path = o.optString("path", "");
        if (path.isEmpty()) {
            String error = o.optString("error", getString(R.string.update_download_failed));
            status.setText(error);
            Log.w(TAG, "download failed: " + error);
            return;
        }
        status.setText(getString(R.string.update_downloaded));
        Log.i(TAG, "UPDATE-DOWNLOAD: bytes=" + o.optInt("bytes", 0) + " file=" + path);
        if (auto) {
            // A test run stops here: installing would replace the build under test.
            Log.i(TAG, "UPDATE-READY: downloaded, not installed");
            return;
        }
        install(new File(path));
    }

    private void install(File apk) {
        if (Build.VERSION.SDK_INT >= 26 && !getPackageManager().canRequestPackageInstalls()) {
            // Android will not install an update from an app that has not been allowed to, and
            // only the person can grant it. Say so, and open the exact screen.
            new AlertDialog.Builder(this)
                    .setTitle(getString(R.string.update_install_permission_title))
                    .setMessage(getString(R.string.update_install_permission_message))
                    .setPositiveButton(getString(R.string.update_install_permission_button), (d, w) -> {
                        try {
                            startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                                    Uri.parse("package:" + getPackageName())));
                        } catch (Exception e) {
                            status.setText(getString(R.string.update_install_failed));
                        }
                    })
                    .setNegativeButton(android.R.string.cancel, null)
                    .show();
            return;
        }
        Uri uri = ApkProvider.uriFor(apk);
        Intent i = new Intent(Intent.ACTION_VIEW)
                .setDataAndType(uri, "application/vnd.android.package-archive")
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
        try {
            startActivity(i);
            status.setText(getString(R.string.update_install_opened));
        } catch (Exception e) {
            status.setText(getString(R.string.update_install_failed));
            Log.w(TAG, "no package installer answered", e);
        }
    }
}
