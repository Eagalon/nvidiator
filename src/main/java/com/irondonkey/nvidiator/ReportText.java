// Nvidiator Android: the words a person hears about their own reports.
// A ticket from the tracker has a reference, a subject, a status, a filed time and a thread of
// replies. This turns those into the lines the screens show and the reader speaks, in one place
// with no Android types, so the wording can be checked on a computer (tests/java).
// The order of a line is the order it is useful: what it is, then what it is about, then where it
// stands, because a person scanning a list with their ears stops as soon as they know which one it
// is.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import java.util.Calendar;
import java.util.TimeZone;

final class ReportText {
    /** The door's three statuses. Anything else is not a status this app knows how to say. */
    static final String OPEN = "open";
    static final String FIXED = "fixed";
    static final String CLOSED = "closed";

    static final String HINT_FIXED = "This ticket is fixed. File a new report instead.";
    static final String HINT_CLOSED = "This ticket is closed. File a new report instead.";

    private static final String[] MONTHS = {"January", "February", "March", "April", "May", "June",
            "July", "August", "September", "October", "November", "December"};

    private ReportText() {}

    /** A status as the app says it, or "" for one it does not know. */
    static String statusWord(String status) {
        String s = clean(status).toLowerCase(java.util.Locale.ROOT);
        if (OPEN.equals(s) || FIXED.equals(s) || CLOSED.equals(s)) return s;
        return "";
    }

    /** The line a ticket is in a list: "NVIDIATOR-24, Notification shows no app name, open, 1 reply". */
    static String ticketLabel(String ref, String subject, String status, int replies) {
        StringBuilder b = new StringBuilder();
        String r = clean(ref);
        String s = clean(subject);
        if (!r.isEmpty()) b.append(r);
        if (!s.isEmpty()) {
            if (b.length() > 0) b.append(", ");
            b.append(s);
        }
        String st = statusWord(status);
        if (!st.isEmpty()) {
            if (b.length() > 0) b.append(", ");
            b.append(st);
        }
        if (replies > 0) {
            if (b.length() > 0) b.append(", ");
            b.append(replies == 1 ? "1 reply" : replies + " replies");
        }
        return b.toString();
    }

    /** "Status: open", or "" when the status is not one the app knows. */
    static String statusLine(String status) {
        String st = statusWord(status);
        return st.isEmpty() ? "" : "Status: " + st;
    }

    /** "3 reports from this phone." Never zero: an empty list says so in its own words. */
    static String summaryLine(int count) {
        if (count <= 0) return "";
        return count == 1 ? "1 report from this phone." : count + " reports from this phone.";
    }

    /** What an empty list says, plainly, and where a report would come from. */
    static String emptyLine() {
        return "Nothing has been filed from this phone yet. A bug report or feedback you send from this app appears here.";
    }

    /** "Filed 24 December 2026, 10:58 PM", or "" when the time is missing or unreadable. */
    static String filedLine(String iso) {
        String when = when(iso, null);
        return when.isEmpty() ? "" : "Filed " + when;
    }

    /** The heading over one reply: who wrote it, and when. A reply from this app is "you". */
    static String replyHeading(String author, String from, String iso) {
        return replyHeading(author, from, iso, null);
    }

    static String replyHeading(String author, String from, String iso, TimeZone zone) {
        String who = "app".equals(clean(from).toLowerCase(java.util.Locale.ROOT))
                ? "You, from the app" : clean(author);
        String when = when(iso, zone);
        if (who.isEmpty()) return when;
        if (when.isEmpty()) return who;
        return who + ", " + when;
    }

    /** Whether a reply can be sent: only while the ticket is open, and never on a status the app
     *  cannot read, because a reply the door will refuse is worse than no box at all. */
    static boolean composerOpen(String status) {
        return OPEN.equals(statusWord(status));
    }

    /** What replaces the composer once it closes. The door's own sentence wins when it sent one. */
    static String composerHint(String status, String serverHint) {
        String hint = clean(serverHint);
        if (!hint.isEmpty()) return hint;
        String st = statusWord(status);
        if (FIXED.equals(st)) return HINT_FIXED;
        if (CLOSED.equals(st)) return HINT_CLOSED;
        return "";
    }

    /** A UTC timestamp as the door writes it, in this phone's time. "" when it is not a time. */
    static String when(String iso, TimeZone zone) {
        long t = parseIso(iso);
        if (t < 0) return "";
        Calendar c = Calendar.getInstance(zone == null ? TimeZone.getDefault() : zone);
        c.setTimeInMillis(t);
        int hour = c.get(Calendar.HOUR_OF_DAY);
        int twelve = hour % 12;
        if (twelve == 0) twelve = 12;
        String minutes = c.get(Calendar.MINUTE) < 10 ? "0" + c.get(Calendar.MINUTE) : String.valueOf(c.get(Calendar.MINUTE));
        return c.get(Calendar.DAY_OF_MONTH) + " " + MONTHS[c.get(Calendar.MONTH)] + " " + c.get(Calendar.YEAR)
                + ", " + twelve + ":" + minutes + " " + (hour < 12 ? "AM" : "PM");
    }

    /** Milliseconds for an ISO 8601 timestamp with a zone, or -1. Hand-rolled because java.time
     *  needs a newer Android than this app supports. */
    static long parseIso(String iso) {
        String s = clean(iso);
        if (s.length() < 19) return -1;
        if (s.charAt(4) != '-' || s.charAt(7) != '-' || s.charAt(10) != 'T'
                || s.charAt(13) != ':' || s.charAt(16) != ':') return -1;
        try {
            int year = Integer.parseInt(s.substring(0, 4));
            int month = Integer.parseInt(s.substring(5, 7));
            int day = Integer.parseInt(s.substring(8, 10));
            int hour = Integer.parseInt(s.substring(11, 13));
            int minute = Integer.parseInt(s.substring(14, 16));
            int second = Integer.parseInt(s.substring(17, 19));
            int i = 19;
            int millis = 0;
            if (i < s.length() && s.charAt(i) == '.') {
                int j = i + 1, digits = 0, value = 0;
                while (j < s.length() && Character.isDigit(s.charAt(j)) && digits < 3) {
                    value = value * 10 + (s.charAt(j) - '0');
                    digits++;
                    j++;
                }
                while (j < s.length() && Character.isDigit(s.charAt(j))) j++;
                for (int k = digits; k < 3; k++) value *= 10;
                millis = value;
                i = j;
            }
            int offset = 0;
            if (i < s.length()) {
                char c = s.charAt(i);
                if (c == 'Z' || c == 'z') {
                    i++;
                } else if (c == '+' || c == '-') {
                    if (i + 6 != s.length() || s.charAt(i + 3) != ':') return -1;
                    int oh = Integer.parseInt(s.substring(i + 1, i + 3));
                    int om = Integer.parseInt(s.substring(i + 4, i + 6));
                    offset = (oh * 60 + om) * (c == '-' ? -1 : 1);
                    i += 6;
                } else {
                    return -1;
                }
            }
            if (i != s.length()) return -1;
            if (month < 1 || month > 12 || day < 1 || day > 31 || hour > 23 || minute > 59 || second > 59) return -1;
            Calendar c = Calendar.getInstance(TimeZone.getTimeZone("UTC"));
            c.clear();
            c.set(year, month - 1, day, hour, minute, second);
            c.set(Calendar.MILLISECOND, millis);
            return c.getTimeInMillis() - offset * 60000L;
        } catch (RuntimeException e) {
            return -1;
        }
    }

    private static String clean(String v) {
        return v == null ? "" : v.trim();
    }
}
