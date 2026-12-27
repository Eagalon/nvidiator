// Nvidiator Android: the notice that a newer build exists, for a person who does not have the app
// open. Until now the only sign of an update was a button on the main screen, which needs the app
// to be open to see it; the check itself now runs in the accessibility service, which is the
// process that is alive when the app is closed, and this is what it leaves behind.
//
// It names the version and the channel, because the launcher name no longer distinguishes a dev
// build from a stable one: there is one app called Nvidiator and the version says what it is.
// Tapping it opens the update screen, where the download and Android's own installer take over.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.util.Log;

final class UpdateNotice {
    private static final String TAG = "NvidiatorUpdate";
    /** Its own channel, so a person can silence update notices without silencing the reader. */
    private static final String CHANNEL = "updates";
    private static final int ID = 4711;

    private UpdateNotice() {}

    private static void channel(Context c) {
        if (Build.VERSION.SDK_INT < 26) return;
        NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return;
        NotificationChannel ch = new NotificationChannel(CHANNEL,
                c.getString(R.string.notif_channel_updates), NotificationManager.IMPORTANCE_DEFAULT);
        ch.setDescription(c.getString(R.string.notif_channel_updates_note));
        nm.createNotificationChannel(ch);
    }

    /** Says a newer build exists, in the words the update screen uses. Never throws. */
    static void post(Context c, String version, String channelName) {
        try {
            channel(c);
            NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm == null) return;
            Intent open = new Intent(c, UpdateActivity.class)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
            PendingIntent tap = PendingIntent.getActivity(c, 0, open,
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            Notification.Builder b = Build.VERSION.SDK_INT >= 26
                    ? new Notification.Builder(c, CHANNEL)
                    : new Notification.Builder(c);
            b.setSmallIcon(android.R.drawable.stat_sys_download_done)
                    .setContentTitle(c.getString(R.string.update_notice_title, version))
                    .setContentText(c.getString(R.string.update_notice_text, channelName))
                    .setContentIntent(tap)
                    .setAutoCancel(true)
                    .setOnlyAlertOnce(true);
            nm.notify(ID, b.build());
            Log.i(TAG, "UPDATE-NOTICED: " + version + " channel=" + channelName);
        } catch (Throwable t) {
            Log.w(TAG, "could not post the update notice", t);
        }
    }

    static void clear(Context c) {
        try {
            NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm != null) nm.cancel(ID);
        } catch (Throwable ignored) { }
    }
}
