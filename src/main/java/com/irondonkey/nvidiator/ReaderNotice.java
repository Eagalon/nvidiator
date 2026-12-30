// Nvidiator Android: what the person is told when the reader has been switched off under them.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
//
// A notification alone is not enough here. The person this is for has just lost their screen
// reader, so they cannot read a notification, and the accessibility service that would normally
// speak is exactly what is gone. Two things therefore happen: a notification with sound and
// vibration, which survives the app being closed and can be found later, and one spoken sentence
// from a text-to-speech engine of its own - the phone's engine needs no accessibility service, so a
// process that is still alive can still talk.
//
// The action cannot switch the reader back on: Android gives an app no way to enable its own
// accessibility service, and an app that could would be a hole. What it can do is open the screen
// where the person does it, which is one tap and one switch.
package com.irondonkey.nvidiator;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.os.VibratorManager;
import android.provider.Settings;
import android.speech.tts.TextToSpeech;
import android.util.Log;

final class ReaderNotice {
    private static final String TAG = "NvidiatorGuard";
    /** Its own channel, so it can be silenced without silencing update notices or the reader. */
    static final String CHANNEL = "reader";
    private static final int ID = 4712;

    private ReaderNotice() {}

    static void channel(Context c) {
        if (Build.VERSION.SDK_INT < 26) return;
        NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return;
        NotificationChannel ch = new NotificationChannel(CHANNEL,
                c.getString(R.string.notif_channel_reader), NotificationManager.IMPORTANCE_HIGH);
        ch.setDescription(c.getString(R.string.notif_channel_reader_note));
        // The one person who needs this cannot see it: sound and vibration are the notice, and the
        // screen text is for whoever they ask for help.
        ch.enableVibration(true);
        ch.setShowBadge(true);
        nm.createNotificationChannel(ch);
    }

    /** Says the reader is off, with a way to the screen that turns it back on. Never throws. */
    static void post(Context c) {
        try {
            // Android 13 and later show nothing without the notification permission. The spoken
            // sentence still goes out, because speech needs no permission at all, so this says
            // which notice the person is getting rather than failing silently.
            if (Build.VERSION.SDK_INT >= 33
                    && c.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)
                        != android.content.pm.PackageManager.PERMISSION_GRANTED) {
                Log.i(TAG, "READER-GONE: notifications are not permitted, so the spoken sentence is the only notice");
                return;
            }
            channel(c);
            NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm == null) return;
            Intent open = new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
            PendingIntent tap = PendingIntent.getActivity(c, 0, open,
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            Notification.Builder b = Build.VERSION.SDK_INT >= 26
                    ? new Notification.Builder(c, CHANNEL)
                    : new Notification.Builder(c);
            b.setSmallIcon(android.R.drawable.stat_notify_error)
                    .setContentTitle(c.getString(R.string.reader_gone_title))
                    .setContentText(c.getString(R.string.reader_gone_text))
                    .setStyle(new Notification.BigTextStyle().bigText(c.getString(R.string.reader_gone_text)))
                    .setContentIntent(tap)
                    .addAction(new Notification.Action.Builder(null,
                            c.getString(R.string.reader_gone_action), tap).build())
                    .setAutoCancel(true)
                    .setOnlyAlertOnce(true);
            nm.notify(ID, b.build());
            Log.i(TAG, "READER-GONE: posted the notice that the reader is off");
        } catch (Throwable t) {
            Log.w(TAG, "reader gone notice", t);
        }
    }

    /**
     * The pattern that stands in for the sentence. Its own pattern rather than the notification's
     * buzz: a person who has just lost their reader needs something they can tell apart from a
     * message arriving, and the notification itself may not be permitted at all.
     */
    static void vibratePattern(Context c) {
        try {
            if (Build.VERSION.SDK_INT >= 31) {
                VibratorManager vm = (VibratorManager) c.getSystemService(Context.VIBRATOR_MANAGER_SERVICE);
                Vibrator v = vm == null ? null : vm.getDefaultVibrator();
                if (v != null) v.vibrate(VibrationEffect.createWaveform(NO_SPEECH_PATTERN, -1));
            } else {
                Vibrator v = (Vibrator) c.getSystemService(Context.VIBRATOR_SERVICE);
                if (v != null) {
                    if (Build.VERSION.SDK_INT >= 26) {
                        v.vibrate(VibrationEffect.createWaveform(NO_SPEECH_PATTERN, -1));
                    } else {
                        v.vibrate(NO_SPEECH_PATTERN, -1);
                    }
                }
            }
            Log.i(TAG, "READER-GONE: felt the pattern");
        } catch (Throwable t) {
            Log.w(TAG, "reader gone vibration", t);
        }
    }

    /** Takes the notice away once the reader is back, so it does not sit there lying. */
    static void clear(Context c) {
        try {
            NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm != null) nm.cancel(ID);
        } catch (Throwable ignored) {
        }
    }

    /**
     * A pattern to feel, not the ordinary notification buzz: long, short, long, twice over, so it
     * is recognisable as this and not as a message arriving. It is the fallback for the case the
     * guard exists for - the speech engine slow, cold or missing at the moment the reader went,
     * which is exactly when a person has nothing else.
     */
    private static final long[] NO_SPEECH_PATTERN = {0, 600, 250, 600, 400, 600, 250, 600};
    /** How long the spoken sentence gets to start before the pattern is used instead. */
    private static final long SPEECH_GRACE_MS = 2000;

    /**
     * One sentence, spoken by an engine of its own. A screen reader user who has just lost speech
     * cannot read the notification, and the app's own speech went with the service. If the engine
     * does not start inside two seconds - or answers that it cannot - the phone is made to say it
     * in a pattern instead, because a notice nobody can see and nobody can hear is not a notice.
     */
    static void speak(Context c, String text) {
        try {
            final Handler main = new Handler(Looper.getMainLooper());
            final TextToSpeech[] box = new TextToSpeech[1];
            final boolean[] spoken = {false};
            main.postDelayed(() -> {
                if (!spoken[0]) {
                    Log.i(TAG, "READER-GONE: no speech within two seconds, so the pattern is felt instead");
                    vibratePattern(c);
                }
            }, SPEECH_GRACE_MS);
            box[0] = new TextToSpeech(c.getApplicationContext(), status -> {
                try {
                    if (status != TextToSpeech.SUCCESS || box[0] == null) {
                        // The engine said no. Nothing is coming, so do not wait out the grace period.
                        if (!spoken[0]) {
                            Log.i(TAG, "READER-GONE: the speech engine would not start, so the pattern is felt instead");
                            vibratePattern(c);
                        }
                        return;
                    }
                    spoken[0] = true;
                    box[0].speak(text, TextToSpeech.QUEUE_FLUSH, null, "reader-gone");
                    Log.i(TAG, "READER-GONE: spoke the notice");
                    // The engine is not needed after one sentence, and leaving it bound holds audio
                    // resources on a phone whose reader is already gone.
                    main.postDelayed(() -> {
                        try { if (box[0] != null) box[0].shutdown(); } catch (Throwable ignored) { }
                    }, 10000);
                } catch (Throwable t) {
                    Log.w(TAG, "reader gone speech", t);
                }
            });
        } catch (Throwable t) {
            Log.w(TAG, "reader gone speech", t);
        }
    }
}
