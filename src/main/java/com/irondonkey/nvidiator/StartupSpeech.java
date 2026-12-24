// Nvidiator Android: whether the main screen should speak for itself before the reader is on.
// Plain Java (no Android classes) so it can be tested on a computer.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
//
// The gap this closes: nothing in the app says anything until the accessibility service is
// running, and turning that service on means walking Android Settings, which needs a screen
// reader. Someone who has no reader installed cannot get in at all. MainActivity therefore speaks
// one short line with Android's own text-to-speech when the service is off, and stops the moment
// the service comes up so the two voices never talk over each other.
package com.irondonkey.nvidiator;

public final class StartupSpeech {
    private StartupSpeech() {}

    /** Whether the main screen speaks for itself.
     *
     *  serviceRunning - the accessibility service is enabled and running, so the reader speaks.
     *  voiceAvailable - the phone answered with a usable text-to-speech engine.
     *  enabled        - the person has not turned this off in Settings.
     */
    public static boolean shouldSpeak(boolean serviceRunning, boolean voiceAvailable, boolean enabled) {
        return enabled && !serviceRunning && voiceAvailable;
    }

    /** The one line: what this screen is, then the first thing to do. Never empty. */
    public static String line(String status, String firstAction) {
        String a = status == null ? "" : status.trim();
        String b = firstAction == null ? "" : firstAction.trim();
        if (a.isEmpty()) return b;
        if (b.isEmpty()) return a;
        return a + " " + b;
    }

    /** The reader has started, or this screen is going away: stop talking rather than overlap it. */
    public static boolean shouldStop(boolean serviceRunning) {
        return serviceRunning;
    }

    /** A sentence already spoken on this screen is not spoken again when the screen comes back. */
    public static boolean shouldSpeakAgain(boolean alreadySpoken, boolean serviceRunning) {
        return !alreadySpoken && !serviceRunning;
    }
}
