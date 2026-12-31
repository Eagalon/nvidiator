// Nvidiator Android: Check for updates, and install one without the Play Store.
// The channel is not a choice here: it comes from the version that is installed, so a beta build
// only ever sees beta, pre-release and stable builds. The APK is downloaded from the release,
// then handed to Android's own package installer.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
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
import java.util.Arrays;

public class UpdateActivity extends Activity {
    private static final String TAG = "NvidiatorUpdate";

    private TextView status, notes;
    private Button checkButton, installButton, skipButton;
    private JSONObject found;
    /** Where the check reads releases from. A debug build can be pointed elsewhere for a test. */
    private String feed = BuildConfig.RELEASES_API;
    /** Where this channel's update path lives. Pointed elsewhere in a debug build, like the feed. */
    private String patches = Updater.patchesBase();
    /** Debug only: check and download without a tap, so an emulator run can prove the path. */
    private boolean auto = false;
    /** Whether this run may go on to the installer. Always false in a release build: the answer
     *  comes from TestBypass, whose release half is a constant. A test run stops before installing
     *  because installing would replace the build under test - and that guard is exactly why a
     *  broken handoff stayed invisible for two releases. */
    private boolean installAnyway = false;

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
            String p = getIntent().getStringExtra("patches");
            if (p != null && !p.isEmpty()) patches = p;
            auto = getIntent().getBooleanExtra("autoupdate", false);
            // BuildConfig.DEBUG first, on purpose: in a release build it is a constant false, so
            // the compiler removes the rest of this expression and the call is not in the APK.
            installAnyway = BuildConfig.DEBUG && TestBypass.installAnyway(getIntent());
            if (feed.startsWith("http://")) PyNet.call("nvidiator.updateClient", "allowInsecure");
        }
        check(false);
    }

    private void check(boolean manual) {
        checkButton.setEnabled(false);
        // If the core is not up yet, say what is happening: the update client is Python, and a
        // check asked for before it exists has nothing to ask. Silence here reads as "nothing
        // found", which is the one thing it is not.
        status.setText(NvdaPy.ready()
                ? getString(R.string.update_checking)
                : getString(R.string.update_starting));
        new Thread(() -> {
            JSONObject o = Updater.check(this, feed);
            // Only a check that actually ran counts as one. Recording a check that could not run
            // would silence the next launch check for six hours, which is the same mistake as
            // saying "up to date" without looking.
            if (!UpdateAnswer.tryAgainLater(o.optString("state", UpdateAnswer.UNREADABLE))) {
                Prefs.put(this, Updater.LAST_CHECK, String.valueOf(System.currentTimeMillis()));
            }
            runOnUiThread(() -> show(o, manual));
        }).start();
    }

    private void show(JSONObject o, boolean manual) {
        checkButton.setEnabled(true);
        // The state decides, not the presence of fields: an object with no "available" used to
        // mean "up to date", and an empty one meant it too, which is how a check that never ran
        // could tell someone they were current.
        String state = o.optString("state", UpdateAnswer.UNREADABLE);
        if (UpdateAnswer.tryAgainLater(state)) {
            status.setText(getString(R.string.update_could_not_check));
            installButton.setVisibility(Button.GONE);
            skipButton.setVisibility(Button.GONE);
            notes.setVisibility(TextView.GONE);
            if (manual) Ui.speak(getString(R.string.update_could_not_check));
            return;
        }
        String error = o.optString("error", "");
        if (UpdateAnswer.ERROR.equals(state) && !error.isEmpty()) {
            status.setText(error);
            installButton.setVisibility(Button.GONE);
            skipButton.setVisibility(Button.GONE);
            notes.setVisibility(TextView.GONE);
            return;
        }
        if (!UpdateAnswer.AVAILABLE.equals(state)) {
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
        // One update file at a time, and the old one goes before the new one is written.
        ApkProvider.clean(this, null);
        status.setText(getString(R.string.update_downloading));
        final String version = found.optString("version", "");
        if (!auto) {
            // A foreground service, so the download survives this screen closing, the app going to
            // the background and the phone sleeping, and so its progress and its failure are both
            // visible from anywhere. A test still runs it here, because the test reads this log.
            UpdateDownloadService.start(this, url, name, version, false);
            status.setText(getString(R.string.update_downloading_background));
            return;
        }
        new Thread(() -> {
            // A patch first: it is a few MB instead of the whole APK. If anything about it is in
            // doubt - no patch for this build, a checksum that does not match, a signature that is
            // not this app's - this returns null and the full download happens as it always has.
            String patched = tryPatch(version);
            if (patched != null) {
                runOnUiThread(() -> downloaded(patchedAnswer(patched)));
                return;
            }
            String answer = PyNet.call("nvidiator.updateClient", "downloadJson",
                    url, ApkProvider.dir(this).getAbsolutePath(), name);
            runOnUiThread(() -> downloaded(answer));
        }).start();
    }

    /** The new APK rebuilt from this install, or null to download the whole thing instead. */
    private String tryPatch(String version) {
        try {
            String answer = PyNet.call("nvidiator.patchUpdate", "patchJson",
                    BuildConfig.VERSION_NAME, Updater.abi(), getApplicationInfo().sourceDir,
                    ApkProvider.dir(this).getAbsolutePath(), version, Updater.channel(), patches);
            JSONObject o = new JSONObject(answer == null ? "{}" : answer);
            String path = o.optString("patched", "");
            if (path.isEmpty()) {
                Log.i(TAG, "UPDATE-PATCH-SKIPPED: " + o.optString("fallback", "no patch"));
                return null;
            }
            File apk = new File(path);
            if (!sameSignature(apk)) {
                // The rebuilt file is not signed by the key this app was installed with. Nothing
                // else matters after this: it is deleted and the full download runs.
                Log.w(TAG, "UPDATE-PATCH-REJECTED: the rebuilt APK is signed by another key");
                //noinspection ResultOfMethodCallIgnored
                apk.delete();
                return null;
            }
            Log.i(TAG, "UPDATE-PATCHED: bytes=" + o.optInt("bytes", 0)
                    + " patchBytes=" + o.optInt("patchBytes", 0));
            return path;
        } catch (Exception e) {
            Log.w(TAG, "UPDATE-PATCH-REJECTED: the patch could not be used", e);
            return null;
        }
    }

    /** The same shape the full download answers with, so one handler reads both. */
    private String patchedAnswer(String path) {
        JSONObject o = new JSONObject();
        try {
            o.put("path", path);
            o.put("bytes", new File(path).length());
        } catch (Exception e) {
            return "{}";
        }
        return o.toString();
    }

    /** Whether this APK is signed by the same key as the app that is running. */
    private boolean sameSignature(File apk) {
        try {
            PackageManager pm = getPackageManager();
            int flags = Build.VERSION.SDK_INT >= 28
                    ? PackageManager.GET_SIGNING_CERTIFICATES
                    : PackageManager.GET_SIGNATURES;
            PackageInfo mine = pm.getPackageInfo(getPackageName(), flags);
            PackageInfo theirs = pm.getPackageArchiveInfo(apk.getAbsolutePath(), flags);
            if (theirs == null || !getPackageName().equals(theirs.packageName)) return false;
            return Arrays.equals(certificates(mine), certificates(theirs));
        } catch (Exception e) {
            return false;
        }
    }

    private static byte[] certificates(PackageInfo info) {
        Signature[] signatures;
        if (Build.VERSION.SDK_INT >= 28) {
            if (info.signingInfo == null) return new byte[0];
            signatures = info.signingInfo.hasMultipleSigners()
                    ? info.signingInfo.getApkContentsSigners()
                    : info.signingInfo.getSigningCertificateHistory();
        } else {
            signatures = info.signatures;
        }
        if (signatures == null || signatures.length == 0) return new byte[0];
        return signatures[0].toByteArray();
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
        // Each channel has its own signing key, so an APK signed by another channel's key cannot
        // install over this app. Say that plainly instead of letting the installer fail.
        if (!sameSignature(new File(path))) {
            status.setText(getString(R.string.update_other_channel));
            Log.w(TAG, "UPDATE-CHANNEL-MISMATCH: the APK is signed for another channel");
            //noinspection ResultOfMethodCallIgnored
            new File(path).delete();
            return;
        }
        status.setText(getString(R.string.update_downloaded));
        Log.i(TAG, "UPDATE-DOWNLOAD: bytes=" + o.optInt("bytes", 0) + " file=" + path);
        if (auto && !installAnyway) {
            // A test run stops here: installing would replace the build under test. A test that
            // asks to see the installer says so with its own extra, because the handoff is a thing
            // only a device can prove.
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
        try {
            startActivity(ApkHandoff.intent(this, apk));
            status.setText(getString(R.string.update_install_opened));
        } catch (Exception e) {
            status.setText(getString(R.string.update_install_failed));
            Log.w(TAG, "no package installer answered", e);
        }
    }
}
