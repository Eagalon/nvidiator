// Nvidiator Android: the last uncaught exception, kept where it can be read and sent.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.Build;
import android.util.Log;

import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStreamWriter;
import java.io.PrintWriter;
import java.io.StringWriter;
import java.io.Writer;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.List;

/**
 * What the app knows when it dies.
 *
 * An uncaught exception used to leave nothing behind: the process went, and the only trace was in
 * logcat, which a person on a phone cannot read. The first signed build crashed when OK was pressed
 * in an add-on's settings and there was no way to find out why, which is the reason this exists.
 *
 * It does three things and nothing else. It keeps the last few hundred log lines in memory, so a
 * crash can say what the app was doing. When an uncaught exception arrives it writes the stack, the
 * last log lines and what the build is into files/crash-last.txt, keeping the one before it as
 * crash-prev.txt, and then lets the platform handle the crash as it always did. And on the next
 * start it offers to send that file through the report screen that already exists - one notification,
 * once per crash, nothing on the network unless the person taps it and presses Send.
 *
 * It never runs unless something crashes, needs no permission the app does not already have, and
 * swallows its own failures: a crash reporter that crashes is worse than none.
 */
public final class CrashLog {
    private static final String TAG = "NvidiatorCrash";
    static final String FILE = "crash-last.txt";
    static final String PREV = "crash-prev.txt";
    private static final int KEEP_LINES = 300;
    private static final int MAX_REPORT_CHARS = 12000;
    private static final String PREFS = "crash";
    private static final String KEY_OFFERED = "offeredFor";
    private static final String CHANNEL_ID = "nvidiator";
    private static final int NOTIFICATION_ID = 11;

    private static final Deque<String> recent = new ArrayDeque<>();
    private static Context app;
    private static volatile boolean installed;

    private CrashLog() {
    }

    /** Installs the handler once, from the Application. Safe to call again. */
    public static void install(Context context) {
        if (context == null) return;
        app = context.getApplicationContext();
        if (installed) return;
        installed = true;
        final Thread.UncaughtExceptionHandler previous = Thread.getDefaultUncaughtExceptionHandler();
        Thread.setDefaultUncaughtExceptionHandler((thread, error) -> {
            try {
                write(app, thread, error);
            } catch (Throwable ignored) {
                // Never let the reporter replace the crash it was called for.
            }
            if (previous != null) {
                // Which path took the crash is a fact worth saying out loud: a crash the platform
                // handled and a crash the app had to stop itself are different stories for whoever
                // reads the log, and a device check should not have to infer it.
                Log.i(TAG, "CRASH-HANDLED: handed to the platform's handler");
                previous.uncaughtException(thread, error);
            } else {
                Log.i(TAG, "CRASH-HANDLED: no platform handler, so the app stops itself");
                // No platform handler to hand over to. Dying is the point: a crash that leaves the
                // app running with half its state is worse than one that stops, and the check that
                // proves this on an emulator failed the first time because the process survived.
                android.os.Process.killProcess(android.os.Process.myPid());
                System.exit(10);
            }
        });
    }

    /** One line for the record, kept in memory for the next crash. Cheap: called from hot paths. */
    public static void note(String line) {
        if (line == null) return;
        synchronized (recent) {
            if (recent.size() >= KEEP_LINES) recent.removeFirst();
            recent.addLast(android.text.format.DateFormat.format("HH:mm:ss", System.currentTimeMillis()) + " " + line);
        }
    }

    /** The last events, oldest first, as one block of text: what a report carries as "app events". */
    static String recentText() {
        StringBuilder b = new StringBuilder();
        for (String line : recentLines()) b.append(line).append('\n');
        return b.toString();
    }

    private static List<String> recentLines() {
        synchronized (recent) {
            return new ArrayList<>(recent);
        }
    }

    /** Writes the crash to a file. Returns the file, or null when it could not be written. */
    static File write(Context context, Thread thread, Throwable error) {
        if (context == null) return null;
        File dir = context.getFilesDir();
        if (dir == null) return null;
        File target = new File(dir, FILE);
        File previous = new File(dir, PREV);
        if (target.exists()) {
            // Keep exactly one older crash: the newest is the one a person is asked about, and the
            // one before it is there when the first turns out to be a symptom rather than the cause.
            if (previous.exists() && !previous.delete()) Log.w(TAG, "old crash file kept");
            if (!target.renameTo(previous)) Log.w(TAG, "crash file not rotated");
        }
        String text = describe(context, thread, error);
        File tmp = new File(dir, FILE + ".tmp");
        try (Writer w = new OutputStreamWriter(new FileOutputStream(tmp), "UTF-8")) {
            w.write(text);
        } catch (Throwable t) {
            Log.w(TAG, "crash report could not be written", t);
            return null;
        }
        if (!tmp.renameTo(target)) {
            Log.w(TAG, "crash report not moved into place");
            return null;
        }
        Log.i(TAG, "CRASH-WRITTEN: " + text.length() + " chars");
        return target;
    }

    /** The text of a crash report: what the build is, what died, the stack, and the last log lines. */
    static String describe(Context context, Thread thread, Throwable error) {
        StringBuilder b = new StringBuilder(4096);
        b.append("Nvidiator crash report\n");
        b.append("Version: ").append(safe(() -> BuildConfig.VERSION_NAME)).append('\n');
        b.append("Label: ").append(safe(() -> context.getString(R.string.app_version_label))).append('\n');
        b.append("Channel: ").append(safe(() -> Updater.channelName(context, Updater.channel()))).append('\n');
        b.append("Package: ").append(safe(context::getPackageName)).append('\n');
        b.append("Android: ").append(Build.VERSION.RELEASE).append(" (API ").append(Build.VERSION.SDK_INT).append(")\n");
        b.append("Device: ").append(Build.MANUFACTURER).append(' ').append(Build.MODEL).append('\n');
        b.append("Thread: ").append(thread == null ? "?" : thread.getName()).append('\n');
        b.append("When: ").append(android.text.format.DateFormat.format("yyyy-MM-dd HH:mm:ss", System.currentTimeMillis())).append('\n');
        b.append("\n--- stack ---\n");
        if (error != null) {
            StringWriter sw = new StringWriter();
            error.printStackTrace(new PrintWriter(sw));
            b.append(sw);
        } else {
            b.append("(no exception object)\n");
        }
        b.append("\n--- last log lines ---\n");
        for (String line : recentLines()) b.append(line).append('\n');
        b.append("\n--- python log ---\n");
        b.append(pythonLog());
        b.append("\n--- end ---\n");
        String text = b.toString();
        return text.length() > MAX_REPORT_CHARS ? text.substring(0, MAX_REPORT_CHARS) + "\n(truncated)\n" : text;
    }

    /** The Python side's log, asked for with a time limit: if the crash was Python's own, asking
     *  may hang, and a crash report that waits forever is a second crash. */
    private static String pythonLog() {
        final String[] out = {"(not available)\n"};
        Thread t = new Thread(() -> {
            try {
                String s = NvdaPy.logText();
                if (s != null && !s.isEmpty()) out[0] = s;
            } catch (Throwable ignored) {
            }
        }, "crash-python-log");
        t.setDaemon(true);
        t.start();
        try {
            t.join(1500);
        } catch (InterruptedException ignored) {
            Thread.currentThread().interrupt();
        }
        return out[0];
    }

    /** The crash file waiting to be sent, or null. */
    static File pending(Context context) {
        if (context == null) return null;
        File f = new File(context.getFilesDir(), FILE);
        return f.isFile() && f.length() > 0 ? f : null;
    }

    /** Deletes the crash files: the person sent it, or said they did not want to. */
    static void clear(Context context) {
        if (context == null) return;
        new File(context.getFilesDir(), FILE).delete();
        new File(context.getFilesDir(), PREV).delete();
    }

    /**
     * Offers to send a crash, once per crash, on the next start. A notification rather than a
     * screen: the crash may have been the reader's own service, which starts with no window, and
     * a notification waits for the person instead of interrupting them.
     */
    public static void offerIfPending(Context context) {
        try {
            File f = pending(context);
            if (f == null) return;
            if (Build.VERSION.SDK_INT >= 33
                    && context.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)
                    != PackageManager.PERMISSION_GRANTED) {
                Log.i(TAG, "CRASH-OFFER: skipped, notifications not permitted");
                return;
            }
            SharedPreferences prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
            String stamp = f.lastModified() + ":" + f.length();
            if (stamp.equals(prefs.getString(KEY_OFFERED, ""))) {
                Log.i(TAG, "CRASH-OFFER: already offered for this crash");
                return;
            }
            String text = read(f);
            NotificationManager nm = (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm == null) return;
            if (Build.VERSION.SDK_INT >= 26) {
                nm.createNotificationChannel(new NotificationChannel(CHANNEL_ID,
                        context.getString(R.string.notif_channel), NotificationManager.IMPORTANCE_DEFAULT));
            }
            Intent send = new Intent(context, ReportActivity.class);
            send.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            send.putExtra(ReportActivity.EXTRA_KIND, "bug");
            send.putExtra(ReportActivity.EXTRA_SUBJECT, context.getString(R.string.crash_report_subject));
            send.putExtra(ReportActivity.EXTRA_BODY, text);
            PendingIntent pi = PendingIntent.getActivity(context, 2, send,
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            Notification.Builder b = Build.VERSION.SDK_INT >= 26
                    ? new Notification.Builder(context, CHANNEL_ID)
                    : new Notification.Builder(context);
            b.setSmallIcon(android.R.drawable.stat_notify_error)
                    .setContentTitle(context.getString(R.string.crash_notif_title))
                    .setContentText(context.getString(R.string.crash_notif_text))
                    .setContentIntent(pi)
                    .setAutoCancel(true);
            nm.notify(NOTIFICATION_ID, b.build());
            prefs.edit().putString(KEY_OFFERED, stamp).apply();
            Log.i(TAG, "CRASH-OFFER: offered, " + text.length() + " chars");
        } catch (Throwable t) {
            Log.w(TAG, "crash offer", t);
        }
    }

    private static String read(File f) {
        try (java.io.InputStream in = new java.io.FileInputStream(f)) {
            java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0 && out.size() < MAX_REPORT_CHARS + 1024) out.write(buf, 0, n);
            return out.toString("UTF-8");
        } catch (Throwable t) {
            return "(the crash file could not be read)";
        }
    }

    private interface Text {
        String get() throws Throwable;
    }

    private static String safe(Text t) {
        try {
            String s = t.get();
            return s == null ? "" : s;
        } catch (Throwable e) {
            return "";
        }
    }
}
