// Nvidiator Android: what a report carries besides the person's own words.
// The door caps a report's body at 8,000 characters (reportClient.BODY_MAX mirrors it), so the
// attachments share that budget with what the person typed. Each is trimmed to its most recent
// activity - the end of the log, which is where the thing that went wrong is - and the report says
// what was cut and out of how much, so nobody reads a trimmed log as the whole story.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

/**
 * Composes a report: the person's words, then the attachments they left ticked, inside the limit
 * the ingest door accepts. No Android types, so the trimming is checked on a plain JVM.
 */
final class ReportAttachments {
    /** The door's body limit, mirrored from reportClient.BODY_MAX. */
    static final int BODY_MAX = 8000;
    /** Shares of the attachment budget. The crash log gets the most: a crash is worth more than an
     *  app log of the same length, because it is the one that cannot be reproduced on request. */
    static final int CRASH_MAX = 3000;
    static final int APPLOG_MAX = 2500;
    static final int SPEECH_MAX = 1500;

    private ReportAttachments() {
    }

    /**
     * @param typed  what the person wrote
     * @param speech the speech history, oldest first
     * @param appLog the app's own log, oldest first
     * @param crash  the crash report, or "" when nothing has crashed
     */
    static String compose(String typed, String speech, String appLog, String crash) {
        StringBuilder out = new StringBuilder(typed == null ? "" : typed.trim());
        int room = BODY_MAX - out.length();
        if (room <= 0) return out.toString();

        // The shares are proportional to what each one has, weighted by its ceiling, so a short
        // crash log does not eat the budget a long app log needs, and the crash log still wins when
        // both are full.
        int wantCrash = crash == null ? 0 : crash.length();
        int wantApp = appLog == null ? 0 : appLog.length();
        int wantSpeech = speech == null ? 0 : speech.length();

        String crashText = section("crash log", crash, share(room, wantCrash, CRASH_MAX, 3));
        String appText = section("app log", appLog, share(room, wantApp, APPLOG_MAX, 2));
        String speechText = section("speech history", speech, share(room, wantSpeech, SPEECH_MAX, 1));

        // Add in the order that matters if the room runs out: the crash first.
        for (String part : new String[]{crashText, appText, speechText}) {
            if (part.isEmpty()) continue;
            if (out.length() + part.length() > BODY_MAX) {
                int left = BODY_MAX - out.length();
                if (left <= 40) break;
                out.append(part, 0, left - 20).append("\n(trimmed)\n");
                break;
            }
            out.append(part);
        }
        return out.toString();
    }

    /** How much of one attachment to keep, from the end. */
    static int share(int room, int want, int ceiling, int weight) {
        if (want <= 0) return 0;
        int proportional = (int) Math.round((double) room * weight / 6.0);
        int keep = Math.min(want, Math.min(ceiling, proportional));
        return Math.max(0, Math.min(keep, room));
    }

    /** One attachment as it appears in the report: a header saying what was kept, then the tail. */
    static String section(String name, String text, int keep) {
        String body = text == null ? "" : text;
        if (body.trim().isEmpty()) {
            return "\n\n--- " + name + ": none ---\n";
        }
        int total = body.length();
        String kept = keep >= total ? body : body.substring(total - Math.max(0, keep));
        String header = keep >= total
                ? "\n\n--- " + name + " (" + total + " characters) ---\n"
                : "\n\n--- " + name + ": last " + kept.length() + " of " + total + " characters ---\n";
        return header + kept;
    }
}
