// Nvidiator Android: when the launch check may run, and what counts as a run.
//
// Two intervals, and they answer different questions. A check that ran keeps the launch check quiet
// for six hours, because there is nothing to look for and a nagging check is worse than a quiet
// one. A check that could not run - the core was not up, the answer could not be read, or the check
// ended in an error - must not go quiet for six hours, because the person then hears nothing at all
// about an update that exists. It is retried instead, in about twenty minutes: often enough that a
// dropped connection costs little, rare enough that it cannot hammer the host or GitHub.
//
// No Android and no JSON types, so the rule is checked on a plain JVM in tests/java.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

final class LaunchGate {
    /** How long a check that really ran keeps the next launch check quiet. */
    static final long CHECK_INTERVAL_MS = 6L * 60 * 60 * 1000;
    /** How long a check that could not run waits before it is tried again. */
    static final long RETRY_INTERVAL_MS = 20L * 60 * 1000;

    private LaunchGate() {}

    /**
     * Whether a launch check should run now.
     *
     * @param now       the wall clock, in milliseconds
     * @param lastCheck when a check last really ran, or 0 when none has
     * @param lastTry   when a check was last attempted whatever the outcome, or 0 when none was
     */
    static boolean shouldCheck(long now, long lastCheck, long lastTry) {
        if (lastCheck > 0 && now - lastCheck < CHECK_INTERVAL_MS) return false;
        if (lastTry > 0 && now - lastTry < RETRY_INTERVAL_MS) return false;
        return true;
    }

    /** Whether an answer means the check really ran, so it may be recorded as one. */
    static boolean stampsRun(String state) {
        return !UpdateAnswer.tryAgainLater(state);
    }
}
