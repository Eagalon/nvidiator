// Nvidiator Android: what a notification is announced as.
// Plain Java (no Android classes) so it can be tested on a computer.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
//
// NVIDIATOR-24: on a lock screen a notification's content was read and the app it came from was
// not, so "Got msg on telegram" was announced as "Sam: are you free later" with nothing saying
// which app it was. The event carries the package, not a label, so the service resolves the label
// and this decides how the two are put together: the app first, then what it said, which is the
// order TalkBack and NVDA use and the order that tells a person whether to stop and listen.
package com.irondonkey.nvidiator;

public final class NotificationSpeech {
    private NotificationSpeech() {}

    /** Whether this event is spoken: toasts always, notifications when they are turned on. */
    public static boolean shouldSpeak(boolean isToast, boolean notificationsEnabled) {
        return isToast || notificationsEnabled;
    }

    /** "Telegram: Sam: are you free later" - the app, then the content.
     *
     *  Either half may be missing: a notification with no text says only the app, so the person
     *  still learns something arrived and from where; one whose package cannot be named (a
     *  system process, an uninstalled app) says only the text, rather than a package id nobody
     *  would recognise. */
    public static String announce(String appName, String text) {
        String app = appName == null ? "" : appName.trim();
        String said = text == null ? "" : text.trim();
        if (app.isEmpty()) return said;
        if (said.isEmpty()) return app;
        return app + ": " + said;
    }
}
