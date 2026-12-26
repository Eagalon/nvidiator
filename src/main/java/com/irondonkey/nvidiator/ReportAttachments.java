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

    /** How many lines of speech history a report carries as a file. The history keeps 500; a report
     *  sends the most recent 200, and the box on the screen says so. A speech log is other people's
     *  content - whatever the phone happened to say aloud - so what leaves the device is bounded
     *  and stated rather than everything the app has ever spoken. */
    static final int SPEECH_LINES = 200;

    /** The most bytes one uploaded file may be.
     *
     *  <p>Probing the deployed door on 26 December 2026 found a 502 from the proxy above about a
     *  megabyte. The cause was not size: the client sends "Expect: 100-continue" once a body passes
     *  1 MB, and the door answered HTTP/1.0 and read only Content-Length, so the two deadlocked and
     *  the proxy reported a broken pipe. The door now reads the body to the end in any encoding and
     *  answers 413 above 5 MB in all three styles, proved with a real token.
     *
     *  <p>The app stays at 1,000,000 bytes for this build: well above what 200 lines of speech, an
     *  app log or a crash file needs, and nothing should ride on a limit that has not yet carried a
     *  real upload from a phone. Lifting it once one has is this number and nothing else. */
    static final int UPLOAD_MAX = 1000000;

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

    /**
     * The speech history as a report carries it as a file: a line saying what it is and where it
     * came from, then the most recent {@link #SPEECH_LINES} lines.
     *
     * <p>Lines that begin with an app's name came from that app: Nvidiator reads notifications
     * aloud as "Telegram: Sam: are you free later", so the speaker is in the line itself. The header
     * says that, because whoever reads the report should know they are looking at another person's
     * messages before they quote one.
     */
    static String speechForUpload(java.util.List<String> lines) {
        java.util.List<String> all = lines == null ? new java.util.ArrayList<>() : lines;
        int total = all.size();
        int from = Math.max(0, total - SPEECH_LINES);
        StringBuilder out = new StringBuilder();
        out.append("Nvidiator speech history\n");
        out.append("Lines that begin with an app's name were read from that app's notifications, ");
        out.append("not typed into Nvidiator.\n");
        if (from > 0) {
            out.append("Showing the last ").append(total - from).append(" of ").append(total)
                    .append(" lines kept.\n");
        } else {
            out.append("All ").append(total).append(" lines kept.\n");
        }
        out.append("\n");
        for (int i = from; i < total; i++) {
            String line = all.get(i);
            if (line != null) out.append(line).append('\n');
        }
        return out.toString();
    }

    /**
     * One uploaded file, inside {@link #UPLOAD_MAX} bytes, saying what was cut when something was.
     *
     * <p>Returns "" when there is nothing to send: an empty file is not uploaded, because the door
     * answers 400 for an empty body and that would read like the report failing.
     */
    static String forUpload(String text) {
        String body = text == null ? "" : text;
        if (body.trim().isEmpty()) return "";
        return capped(body, 0);
    }

    /**
     * The text inside the limit, saying what was cut when something was.
     *
     * @param reserve bytes to leave free for a header that has to survive the cut
     */
    private static String capped(String text, int reserve) {
        byte[] bytes = utf8(text);
        int room = Math.max(0, UPLOAD_MAX - reserve);
        if (bytes.length <= room) return text;
        // The header is part of the file, so it is paid for out of the same budget.
        String note = "Nvidiator: this file was cut to fit the tracker's limit. Showing the last "
                + "%d of " + text.length() + " characters.\n\n";
        int keep = Math.max(0, room - (note.length() + 12));
        // Cut on a character boundary, from the end: the end of a log is where the fault is.
        int from = bytes.length - keep;
        while (from < bytes.length && (bytes[from] & 0xC0) == 0x80) from++;
        String tail = new String(bytes, from, bytes.length - from,
                java.nio.charset.StandardCharsets.UTF_8);
        return String.format(java.util.Locale.ROOT, note, tail.length()) + tail;
    }

    /**
     * The line a file carries when the person trimmed it in the preview before sending.
     *
     * <p>Whoever reads the report should not mistake an edited log for the whole one: the counts say
     * how much of what they were shown they kept, and the cap note below it still says what the
     * tracker's limit cut, so both kinds of trimming are stated in the file itself.
     */
    static String editNote(int kept, int shown) {
        return "Nvidiator: the person trimmed this file before sending it: " + kept
                + " of the " + shown + " characters they were shown.\n\n";
    }

    /**
     * The text a file uploads as once the person has edited it: their text, byte for byte, behind
     * the line that says they trimmed it. {@code edited} of null means they left it alone, and then
     * this is exactly {@link #forUpload(String)}.
     */
    static String forUpload(String shown, String edited) {
        if (edited == null) return forUpload(shown);
        if (edited.trim().isEmpty()) return "";
        // The cap keeps the end of a log, and the edit line belongs at the front: so the cap is
        // applied to their text with the room for that line held back, and the line is put on
        // afterwards. Otherwise a big edited file would lose the one line that says a person
        // trimmed it, which is the line a reader needs most.
        String note = editNote(edited.length(), shown == null ? 0 : shown.length());
        return note + capped(edited, utf8(note).length);
    }

    /** Whether an edited file will also be cut by the tracker's limit. */
    static boolean cutAfterEdit(String shown, String edited) {
        if (edited == null) return false;
        int reserve = utf8(editNote(edited.length(), shown == null ? 0 : shown.length())).length;
        return utf8(edited).length > Math.max(0, UPLOAD_MAX - reserve);
    }

    /** Whether {@link #forUpload} would cut this text rather than send it whole. */
    static boolean cut(String text) {
        return utf8(text).length > UPLOAD_MAX;
    }

    /**
     * The sha256 of exactly these characters as UTF-8, which is what the uploader sends.
     *
     * <p>Two links in the chain can change the bytes: Java's UTF-8 encoding on the way out, and the
     * door's own storage. The client hashes what it puts on the wire and refuses an answer whose
     * hash differs; this is the hash of the text handed to it, so the screen can compare the two and
     * say when the text changed in between instead of trusting that it did not.
     */
    static String sha256(String text) {
        try {
            byte[] d = java.security.MessageDigest.getInstance("SHA-256").digest(utf8(text));
            StringBuilder hex = new StringBuilder(64);
            for (byte b : d) hex.append(String.format(java.util.Locale.ROOT, "%02x", b));
            return hex.toString();
        } catch (Exception e) {
            return "";
        }
    }

    private static byte[] utf8(String text) {
        try {
            return (text == null ? "" : text).getBytes("UTF-8");
        } catch (Exception e) {
            return new byte[0];
        }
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
