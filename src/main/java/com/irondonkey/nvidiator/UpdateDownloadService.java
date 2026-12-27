// Nvidiator Android: fetches an update in the background, so leaving the screen does not kill it.
//
// The update used to download on a plain thread inside the update screen. Leaving that screen left
// the download running with nothing showing it and no way back to it, and a phone that slept could
// end it silently. This is a foreground service: it has a notification the whole time, so the
// system keeps it alive, the person can see how it is going from anywhere, and if it dies the
// notification stays behind saying so with a way to try again.
//
// What it does is what the screen used to do, in the same order: try the patch for this build, fall
// back to the whole APK, check the signature against the app that is installed, then hand the file
// to Android's installer. The last tap is always the person's: without device-owner rights an app
// cannot install a package silently, and this does not pretend otherwise.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.app.Notification;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.net.Uri;
import android.os.Build;
import android.os.IBinder;
import android.util.Log;

import org.json.JSONObject;

import java.io.File;
import java.util.Arrays;

public class UpdateDownloadService extends Service {
    private static final String TAG = "NvidiatorUpdate";
    /** One notification, updated in place: available, downloading, downloaded, stopped. */
    static final int ID = 4712;

    static final String EXTRA_URL = "url";
    static final String EXTRA_ASSET = "asset";
    static final String EXTRA_VERSION = "version";
    /** A device test: fetch it, prove it, and stop before Android's installer opens. */
    static final String EXTRA_TEST = "test";

    private volatile boolean running = false;

    /** Starts the download for an offer the screen already has. */
    static void start(Context c, String url, String asset, String version, boolean test) {
        Intent i = new Intent(c, UpdateDownloadService.class)
                .putExtra(EXTRA_URL, url)
                .putExtra(EXTRA_ASSET, asset)
                .putExtra(EXTRA_VERSION, version)
                .putExtra(EXTRA_TEST, test);
        try {
            if (Build.VERSION.SDK_INT >= 26) c.startForegroundService(i);
            else c.startService(i);
        } catch (Throwable t) {
            Log.w(TAG, "could not start the download service", t);
        }
    }

    @Override
    public IBinder onBind(Intent i) { return null; }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null) { stopSelf(); return START_NOT_STICKY; }
        final String url = intent.getStringExtra(EXTRA_URL);
        final String asset = intent.getStringExtra(EXTRA_ASSET);
        final String version = intent.getStringExtra(EXTRA_VERSION);
        final boolean test = intent.getBooleanExtra(EXTRA_TEST, false);
        if (url == null || url.isEmpty()) { stopSelf(); return START_NOT_STICKY; }
        lastUrl = url;
        lastAsset = asset == null ? "" : asset;
        startForegroundNow(version, getString(R.string.update_downloading));
        if (running) return START_NOT_STICKY;
        running = true;
        new Thread(() -> {
            String path = null;
            String failure = "";
            try {
                // The patch first, exactly as the screen did: a few MB instead of the whole APK.
                path = tryPatch(version);
                if (path == null) {
                    String answer = PyNet.call("nvidiator.updateClient", "downloadJson",
                            url, ApkProvider.dir(this).getAbsolutePath(), asset == null ? "update.apk" : asset);
                    JSONObject o = new JSONObject(answer == null ? "{}" : answer);
                    path = o.optString("path", "");
                    if (path.isEmpty()) failure = o.optString("error", getString(R.string.update_download_failed));
                }
            } catch (Throwable t) {
                Log.w(TAG, "download failed", t);
                failure = getString(R.string.update_download_failed);
            }
            if (path != null && !path.isEmpty()) {
                File apk = new File(path);
                if (!sameSignature(apk)) {
                    //noinspection ResultOfMethodCallIgnored
                    apk.delete();
                    failure = getString(R.string.update_other_channel);
                } else if (test) {
                    Log.i(TAG, "UPDATE-DOWNLOAD: bytes=" + apk.length() + " file=" + path);
                    Log.i(TAG, "UPDATE-READY: downloaded, not installed");
                    postDone(version, null, true);
                    finish();
                    return;
                } else {
                    Log.i(TAG, "UPDATE-DOWNLOAD: bytes=" + apk.length() + " file=" + path);
                    postDone(version, installIntent(apk), false);
                    finish();
                    return;
                }
            }
            Log.w(TAG, "download stopped: " + failure);
            postStopped(version, failure);
            finish();
        }, "update-download").start();
        // Not sticky: if the process dies, the notification stays and offers to try again, which is
        // better than a service that silently restarts a download the person may not want.
        return START_NOT_STICKY;
    }

    private void finish() {
        running = false;
        stopForeground(false);
        stopSelf();
    }

    private void startForegroundNow(String version, String text) {
        Notification n = base(version, text)
                .setOngoing(true)
                .setProgress(0, 0, true)
                .build();
        try {
            if (Build.VERSION.SDK_INT >= 29) {
                startForeground(ID, n, android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
            } else {
                startForeground(ID, n);
            }
        } catch (Throwable t) {
            Log.w(TAG, "could not go to the foreground", t);
        }
    }

    private Notification.Builder base(String version, String text) {
        UpdateNotice.channel(this);
        Notification.Builder b = Build.VERSION.SDK_INT >= 26
                ? new Notification.Builder(this, UpdateNotice.CHANNEL)
                : new Notification.Builder(this);
        Intent open = new Intent(this, UpdateActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        PendingIntent tap = PendingIntent.getActivity(this, 0, open,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        b.setSmallIcon(android.R.drawable.stat_sys_download)
                .setContentTitle(getString(R.string.update_notice_title, version == null ? "" : version))
                .setContentText(text)
                .setContentIntent(tap)
                .setOnlyAlertOnce(true);
        return b;
    }

    /** Downloaded: the tap installs. A test stops here, with the notice saying so. */
    private void postDone(String version, PendingIntent install, boolean test) {
        String text = test ? getString(R.string.update_notice_test_done) : getString(R.string.update_notice_downloaded);
        Notification.Builder b = base(version, text).setOngoing(false).setAutoCancel(!test);
        if (install != null) b.addAction(new Notification.Action.Builder(null,
                getString(R.string.update_install), install).build());
        notify(b.build());
    }

    /**
     * The download did not finish: the phone slept, the network went, the checksum did not match.
     * The notice stays, says what happened in plain words, and offers to try again - the person
     * comes back to an explanation and a button rather than to nothing.
     */
    private void postStopped(String version, String reason) {
        Intent again = new Intent(this, UpdateDownloadService.class)
                .putExtra(EXTRA_URL, lastUrl).putExtra(EXTRA_ASSET, lastAsset).putExtra(EXTRA_VERSION, version);
        PendingIntent retry = PendingIntent.getService(this, 1, again,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification.Builder b = base(version,
                reason == null || reason.isEmpty() ? getString(R.string.update_notice_stopped) : reason)
                .setOngoing(false)
                .setAutoCancel(true);
        b.addAction(new Notification.Action.Builder(null, getString(R.string.update_notice_retry), retry).build());
        notify(b.build());
    }

    private void notify(Notification n) {
        try {
            NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm != null) nm.notify(ID, n);
        } catch (Throwable t) {
            Log.w(TAG, "could not post the download notice", t);
        }
    }

    private volatile String lastUrl = "", lastAsset = "";

    /** The new APK rebuilt from this install, or null to download the whole thing instead. */
    private String tryPatch(String version) {
        try {
            String answer = PyNet.call("nvidiator.patchUpdate", "patchJson",
                    BuildConfig.VERSION_NAME, Updater.abi(), getApplicationInfo().sourceDir,
                    ApkProvider.dir(this).getAbsolutePath(), version, Updater.channel(),
                    Updater.patchesBase());
            JSONObject o = new JSONObject(answer == null ? "{}" : answer);
            String path = o.optString("patched", "");
            if (path.isEmpty()) {
                Log.i(TAG, "UPDATE-PATCH-SKIPPED: " + o.optString("fallback", "no patch"));
                return null;
            }
            File apk = new File(path);
            if (!sameSignature(apk)) {
                Log.w(TAG, "UPDATE-PATCH-REJECTED: the rebuilt APK is signed by another key");
                //noinspection ResultOfMethodCallIgnored
                apk.delete();
                return null;
            }
            Log.i(TAG, "UPDATE-PATCHED: bytes=" + o.optInt("bytes", 0)
                    + " patchBytes=" + o.optInt("patchBytes", 0));
            return path;
        } catch (Throwable t) {
            Log.w(TAG, "UPDATE-PATCH-REJECTED: the patch could not be used", t);
            return null;
        }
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

    /** Android's installer, from a notification rather than a screen. */
    private PendingIntent installIntent(File apk) {
        Uri uri = ApkProvider.uriFor(apk);
        Intent i = new Intent(Intent.ACTION_VIEW)
                .setDataAndType(uri, "application/vnd.android.package-archive")
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
        return PendingIntent.getActivity(this, 2, i,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }
}
