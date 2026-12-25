// Nvidiator Android: what "Check for updates" is allowed to say.
// The one rule this class exists for: a client that was not ready, or an answer that could not be
// read, is never "you are current". Telling someone they are up to date when nothing was looked at
// is worse than telling them the check could not run yet.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

/**
 * The state of an update check, decided from what actually happened rather than from what the
 * answer happened to contain. No Android and no JSON types, so the rule is checked on a plain JVM
 * in tests/java.
 */
final class UpdateAnswer {
    /** The Python core was not up, so the check never ran. */
    static final String NOT_READY = "notReady";
    /** The client answered, but not with something this app could read. */
    static final String UNREADABLE = "unreadable";
    /** The client looked and could not: no network, a refused feed, a channel with no releases. */
    static final String ERROR = "error";
    /** The client looked, and there is nothing newer. The only state that may say "up to date". */
    static final String NONE = "none";
    /** The client looked and found a newer build. */
    static final String AVAILABLE = "available";

    private UpdateAnswer() {}

    /**
     * @param coreReady whether Nvidiator's Python core was running when the check was asked for
     * @param answered  whether the client answered at all
     * @param hasError  whether that answer carried an error
     * @param available whether that answer offered a newer build
     */
    static String state(boolean coreReady, boolean answered, boolean hasError, boolean available) {
        if (!coreReady) return NOT_READY;
        if (!answered) return UNREADABLE;
        if (hasError) return ERROR;
        return available ? AVAILABLE : NONE;
    }

    /** Whether this state may be shown as "Nvidiator is the newest build". Only NONE may. */
    static boolean saysCurrent(String state) {
        return NONE.equals(state);
    }

    /** Whether this state means the check did not happen, so the person should try again.
     *
     *  An error belongs here too, and the owner settled it on 25 December 2026: "no network, a
     *  refused feed, a channel with no releases" is a check that could not look, so treating it as
     *  a check that ran silenced the six hours after it - for the person who most needed to hear
     *  about an update. It is retried in about twenty minutes instead (LaunchGate). */
    static boolean tryAgainLater(String state) {
        return NOT_READY.equals(state) || UNREADABLE.equals(state) || ERROR.equals(state);
    }
}
