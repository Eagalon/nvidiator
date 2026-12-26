// Nvidiator Android: the addresses the About screen opens.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

/**
 * Where this app points at itself, in one place, with no Android types, so the addresses can be
 * checked on a plain JVM (tests/java) and pinned by a test that fails on a typo.
 *
 * <p>The person reading the About screen cannot check a link by looking at it, which is the whole
 * problem with a link in a screen reader: a wrong handle sends them to a stranger's channel and
 * nothing on the way there says so. So the addresses are constants here rather than literals in the
 * screen, and {@link #openable} refuses anything that is not https on a host this app means.
 */
final class AboutLinks {
    /** Every published build: the distribution channel (docs/update-channels.md). */
    static final String RELEASES = "https://github.com/Eagalon/nvidiator/releases";
    /** The Telegram channel the release announcements are posted to. */
    static final String TELEGRAM = "https://t.me/nvidiator";
    /** The source, for anyone who wants to read it or build it. */
    static final String SOURCE = "https://github.com/Eagalon/nvidiator";

    /** Every address the About screen shows, in the order it shows them. */
    static final String[] ALL = {RELEASES, TELEGRAM, SOURCE};

    /** The hosts this app is willing to hand to another app. A new address means a new host here. */
    private static final String[] HOSTS = {"github.com", "t.me"};

    private AboutLinks() {}

    /** The host of an address, or "" when it is not one. Userinfo and a port are dropped, so
     *  https://github.com@evil.example/ reads as evil.example and is refused, not as github.com. */
    static String host(String url) {
        if (url == null) return "";
        int at = url.indexOf("://");
        if (at <= 0) return "";
        String rest = url.substring(at + 3);
        int end = rest.length();
        for (int i = 0; i < rest.length(); i++) {
            char c = rest.charAt(i);
            if (c == '/' || c == '?' || c == '#') {
                end = i;
                break;
            }
        }
        String h = rest.substring(0, end);
        int userinfo = h.lastIndexOf('@');
        if (userinfo >= 0) h = h.substring(userinfo + 1);
        int port = h.indexOf(':');
        if (port >= 0) h = h.substring(0, port);
        return h.toLowerCase(java.util.Locale.ROOT);
    }

    /** Whether this address may be opened: https, a host this app means, and no stray characters.
     *  A false here is a bug in the constants, and the screen says so instead of opening it. */
    static boolean openable(String url) {
        if (url == null || url.isEmpty()) return false;
        if (!url.equals(url.trim())) return false;
        if (!url.startsWith("https://")) return false;
        for (int i = 0; i < url.length(); i++) {
            if (url.charAt(i) <= ' ') return false;
        }
        String h = host(url);
        for (String allowed : HOSTS) {
            if (allowed.equals(h)) return true;
        }
        return false;
    }
}
