// Nvidiator Android: an unofficial Android port of NVDA's sound and feel.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.app.Application;
import android.content.Context;
import android.os.Build;
import android.os.UserManager;
import android.util.Log;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;

/**
 * Direct Boot. The whole app context lives in device-protected storage, the one area of
 * the phone that can be read before the first unlock after a restart. Everything that
 * goes through getApplicationContext() (settings, add-ons and their saved settings,
 * speech history, Python's own files, eSpeak's data) is therefore there too, so the
 * reader can start, speak and load its add-ons at the lock screen.
 *
 * Older builds kept those files in the normal (credential-protected) storage. They are
 * copied over once, the first time the phone is unlocked with this build installed.
 */
public class NvidiatorApp extends Application {
    private static final String TAG = "Nvidiator";
    private static Context credentialBase;      // the app's normal storage; only usable once unlocked
    private static volatile boolean migrated = false;

    @Override
    protected void attachBaseContext(Context base) {
        credentialBase = base;
        Context dp = base;
        if (Build.VERSION.SDK_INT >= 24) {
            try { dp = base.createDeviceProtectedStorageContext(); } catch (Throwable t) { dp = base; }
        }
        super.attachBaseContext(dp);
    }

    @Override
    public void onCreate() {
        super.onCreate();
        // Before anything else: if this process dies, the reason has to survive it. The offer is
        // made after the migration so the crash file, which lives in the same storage, is where the
        // handler will look for it.
        CrashLog.install(this);
        // The watch lives in the application object, not in the accessibility service: the whole
        // point is that it is still there when the platform has taken the service away.
        ReaderWatch.start(this);
        migrateIfUnlocked(this);
        registerIfNeeded();
        CrashLog.offerIfPending(this);
        CrashLog.note("app started, version " + BuildConfig.VERSION_NAME);
    }

    /** Registers this installation with the tracker once, so reports filed from the app carry the
     *  token that makes them this phone's own and can be read back in My reports. Off the main
     *  thread, and only once the phone is unlocked: the token is kept under a keystore key that
     *  cannot be read before the first unlock. A phone with no network keeps trying on later
     *  launches, and reports filed meanwhile are unattributed rather than refused. */
    private void registerIfNeeded() {
        try {
            if (!isUnlocked(this)) return;
            if (!DeviceToken.token(this).isEmpty()) return;
            // ensure(), not register(): if the first screen asks for a token while this is in
            // flight, it waits for this one instead of starting a second registration.
            Thread t = new Thread(() -> DeviceToken.ensure(this), "nvidiator-register");
            t.setDaemon(true);
            t.start();
        } catch (Throwable ignored) {
        }
    }

    public static boolean isUnlocked(Context c) {
        try {
            if (Build.VERSION.SDK_INT < 24) return true;
            UserManager um = (UserManager) c.getSystemService(Context.USER_SERVICE);
            return um == null || um.isUserUnlocked();
        } catch (Throwable t) {
            return true;
        }
    }

    /** Copies the old normal-storage files into device-protected storage, once. Safe to
     *  call any number of times and from any thread; does nothing while the phone is locked. */
    public static synchronized void migrateIfUnlocked(Context app) {
        if (migrated || credentialBase == null || Build.VERSION.SDK_INT < 24) return;
        try {
            if (!isUnlocked(app)) return;
            File dpFiles = app.getFilesDir();
            File marker = new File(dpFiles, ".direct-boot-migrated");
            if (marker.isFile()) { migrated = true; return; }
            File old = credentialBase.getFilesDir();
            if (old != null && !old.equals(dpFiles)) {
                // Add-ons with their saved settings, speech history, bundled defaults.
                for (String name : new String[] {"addons", "speechHistory.txt", "defaults"}) {
                    File from = new File(old, name), to = new File(dpFiles, name);
                    if (from.exists() && !to.exists()) copyTree(from, to);
                    else if (from.isDirectory() && to.isDirectory()) mergeTree(from, to);
                }
            }
            try {
                // The official move: also removes the old copy of the settings file.
                app.moveSharedPreferencesFrom(credentialBase, Prefs.FILE);
            } catch (Throwable t) {
                Log.w(TAG, "settings move", t);
            }
            // The old copies of Python's unpacked files are rebuilt in the new place.
            if (old != null && !old.equals(dpFiles)) {
                for (String name : new String[] {"chaquopy", "nvda"}) deleteTree(new File(old, name));
            }
            dpFiles.mkdirs();
            try (OutputStream o = new FileOutputStream(marker)) { o.write('1'); }
            migrated = true;
            Log.i(TAG, "direct boot: files moved to device-protected storage");
        } catch (Throwable t) {
            Log.w(TAG, "direct boot migration", t);
        }
    }

    private static void deleteTree(File f) {
        try {
            File[] list = f.listFiles();
            if (list != null) for (File c : list) deleteTree(c);
            f.delete();
        } catch (Throwable ignored) { }
    }

    private static void mergeTree(File from, File to) throws Exception {
        File[] list = from.listFiles();
        if (list == null) return;
        for (File f : list) {
            File t = new File(to, f.getName());
            if (!t.exists()) copyTree(f, t);
            else if (f.isDirectory() && t.isDirectory()) mergeTree(f, t);
        }
    }

    private static void copyTree(File from, File to) throws Exception {
        if (from.isDirectory()) {
            to.mkdirs();
            File[] list = from.listFiles();
            if (list != null) for (File f : list) copyTree(f, new File(to, f.getName()));
        } else {
            File parent = to.getParentFile();
            if (parent != null) parent.mkdirs();
            try (InputStream in = new FileInputStream(from); OutputStream out = new FileOutputStream(to)) {
                byte[] buf = new byte[65536];
                int n;
                while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            }
        }
    }
}
