// Nvidiator Android: watches for the platform taking the reader away, and says so.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
//
// The drop of 28 and 29 December 2026: the platform cleared the reader's accessibility service
// while the app's process stayed alive, and the person was left with no speech and no way to read
// anything about it. The service is destroyed by that, so the watch cannot live in the service - it
// lives in the application object, which exists for as long as the process does.
//
// What that means, said plainly: this covers the drop that was actually seen, where the process
// survives the service. If the whole process is killed there is nothing of ours running to notice,
// and nothing this app could do about it anyway - an app cannot enable its own accessibility
// service. A process that is killed by the platform is normally rebound by it, because the setting
// still names the service; the case this watch is for is the setting being cleared, which leaves
// the person to turn it back on by hand.
//
// The check is cheap: one preference read every ten seconds, and the platform asked only while the
// reader is meant to be on. ReaderGuard holds the judgement, so the rule can be tested without a
// device.
package com.irondonkey.nvidiator;

import android.accessibilityservice.AccessibilityServiceInfo;
import android.content.Context;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.util.Log;
import android.view.accessibility.AccessibilityManager;

final class ReaderWatch {
    private static final String TAG = "NvidiatorGuard";
    /** Ten seconds is short enough to be useful and long enough to cost nothing. */
    private static final long TICK_MS = 10000;

    private static Handler handler;
    private static Context app;
    private static boolean alerted;

    private ReaderWatch() {}

    /** Called once, from the application object. Safe to call again. */
    static void start(Context c) {
        if (handler != null) return;
        app = c.getApplicationContext();
        handler = new Handler(Looper.getMainLooper());
        handler.postDelayed(ReaderWatch::tick, TICK_MS);
        // A process that starts after the drop - the person opening the app - should say so at once
        // rather than after the first tick.
        check(app);
    }

    private static void tick() {
        try {
            check(app);
        } catch (Throwable t) {
            Log.w(TAG, "reader watch", t);
        }
        if (handler != null) handler.postDelayed(ReaderWatch::tick, TICK_MS);
    }

    /** One look. Kept separate from the loop so a device check or a test can drive it. */
    static void check(Context c) {
        if (c == null) return;
        boolean has = hasService(c);
        if (has) {
            // Back on, by the person or by the platform: forget the last disappearance so the next
            // one is reported too, and take the stale notice away.
            if (alerted) ReaderNotice.clear(c);
            alerted = false;
            return;
        }
        boolean wanted = Prefs.b(c, Prefs.READER_WANTED, false);
        boolean guardOn = Prefs.b(c, Prefs.READER_GUARD, true);
        if (ReaderGuard.decide(guardOn, wanted, has, alerted) != ReaderGuard.Step.ALERT) return;
        alerted = true;
        ReaderNotice.post(c);
        ReaderNotice.speak(c, c.getString(R.string.reader_gone_spoken));
    }

    /** Whether the platform still has this app's accessibility service enabled. */
    static boolean hasService(Context c) {
        String pkg = c.getPackageName();
        // Two sources, and either one saying yes is enough: a notice that fires while the reader is
        // working would be worse than one that waits.
        try {
            AccessibilityManager am = (AccessibilityManager) c.getSystemService(Context.ACCESSIBILITY_SERVICE);
            if (am != null) {
                for (AccessibilityServiceInfo s : am.getEnabledAccessibilityServiceList(
                        AccessibilityServiceInfo.FEEDBACK_ALL_MASK)) {
                    String id = s.getId();
                    if (id != null && id.startsWith(pkg + "/") && id.contains("NvidiatorService")) return true;
                }
            }
        } catch (Throwable ignored) {
        }
        try {
            String setting = Settings.Secure.getString(c.getContentResolver(),
                    Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES);
            if (setting != null && setting.contains(pkg + "/")
                    && setting.contains("NvidiatorService")) return true;
        } catch (Throwable ignored) {
        }
        return false;
    }

    /** The reader is meant to be on: set when the service connects. */
    static void wantOn(Context c) {
        Prefs.get(c).edit().putBoolean(Prefs.READER_WANTED, true).apply();
    }

    /** The reader was turned off on purpose, by the app: nothing to tell the person. */
    static void wantOff(Context c) {
        Prefs.get(c).edit().putBoolean(Prefs.READER_WANTED, false).apply();
        alerted = false;
        ReaderNotice.clear(c);
    }
}
