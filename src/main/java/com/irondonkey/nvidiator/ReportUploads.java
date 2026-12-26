package com.irondonkey.nvidiator;

import java.util.List;
import java.util.function.Supplier;

/**
 * Where the files that go with a report are sent, once the report has a reference.
 *
 * <p>The tracker is adding an attachment endpoint - files per ticket, listed on the ticket page
 * and named in the ticket message. Its contract is not in hand yet, so nothing here guesses at
 * it: the seam is the {@link Sink} method, and the only sink wired in answers that it is not
 * wired. The trimmed text still travels inline in every report, so a report filed today arrives
 * with what the app could fit; the upload is what turns that into the whole log.
 *
 * <p>The content of a file is asked for only when a sink is actually going to send it, so a
 * device with no uploader never pays for reading a log it cannot deliver.
 */
final class ReportUploads {

    /** What a report says about its files while there is nowhere to send them. */
    static final String NOT_WIRED = "attachments: not wired yet";

    /** One file that goes with a report: a name, a type, and how to get its text when wanted. */
    static final class Attachment {
        final String name;
        final String mime;
        final Supplier<String> content;

        Attachment(String name, String mime, Supplier<String> content) {
            this.name = name;
            this.mime = mime;
            this.content = content;
        }

        String text() {
            try {
                String s = content == null ? null : content.get();
                return s == null ? "" : s;
            } catch (Throwable t) {
                return "";
            }
        }
    }

    /** "a.txt", "a.txt and b.txt", "a.txt, b.txt and c.txt" - a list a person reads. */
    static String plainList(List<String> names) {
        if (names == null || names.isEmpty()) return "";
        if (names.size() == 1) return names.get(0);
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < names.size(); i++) {
            if (i > 0) b.append(i == names.size() - 1 ? " and " : ", ");
            b.append(names.get(i));
        }
        return b.toString();
    }

    /** Somewhere to put a filed report's files. */
    interface Sink {
        /** Sends the files for the report filed as {@code ref}. Returns "" when they all went,
         *  or a short sentence saying what did not, which is written to the device log. */
        String send(String ref, List<Attachment> files);
    }

    /** The sink in use. Replaced when the tracker's contract lands; one line, one place. */
    private static Sink sink = (ref, files) -> NOT_WIRED;

    static void use(Sink s) {
        sink = s == null ? (ref, files) -> NOT_WIRED : s;
    }

    /**
     * Sends the files that go with a report that was just filed.
     *
     * @return "" when there was nothing to do or everything went, otherwise what did not.
     */
    static String send(String ref, List<Attachment> files) {
        if (ref == null || ref.isEmpty() || files == null || files.isEmpty()) return "";
        try {
            String answer = sink.send(ref, files);
            return answer == null ? "" : answer;
        } catch (Throwable t) {
            return "attachments: " + t.getClass().getSimpleName();
        }
    }
}
