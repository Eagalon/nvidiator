// Nvidiator Android: one place for the update check, shared by the launch check and the screen.
// The rules (which channel this install follows, what counts as newer) live in
// nvidiator/updateClient.py and are documented in docs/update-channels.md. This class only
// carries the answers between that module and the screens.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.content.Context;
import android.os.Build;

import org.json.JSONObject;

final class Updater {
    /** The version the person chose to skip: it is not offered again, a later one is. */
    static final String DISMISSED = "updateDismissed";
    /** When the launch check last ran, in wall-clock milliseconds. */
    static final String LAST_CHECK = "updateLastCheck";
    /** When the launch check last tried, whatever came of it: this is what the retry waits on. */
    static final String LAST_TRY = "updateLastTry";
    /** A launch check runs at most this often; a manual check always runs. */
    static final long LAUNCH_INTERVAL_MS = LaunchGate.CHECK_INTERVAL_MS;

    private Updater() {}

    /** The ABI to take the APK for: the phone's first supported one, which is its native one. */
    static String abi() {
        String[] all = Build.SUPPORTED_ABIS;
        return all == null || all.length == 0 ? "" : all[0];
    }

    static JSONObject check(Context c) {
        return check(c, BuildConfig.RELEASES_API);
    }

    /** How long a check waits for the Python core before saying it could not check yet. */
    static final long CORE_WAIT_MS = 20000;

    /**
     * Blocks: call on a worker thread. Always returns an object, and always with a "state" from
     * {@link UpdateAnswer}, so a caller can never read "the client was not ready" as "you are
     * current" - which is what an empty object used to look like.
     */
    static JSONObject check(Context c, String feed) {
        boolean coreReady = waitForCore(c);
        if (!coreReady) {
            JSONObject o = new JSONObject();
            try {
                o.put("state", UpdateAnswer.NOT_READY);
                o.put("error", NvdaPy.error() == null ? "" : NvdaPy.error());
            } catch (Exception ignored) {
            }
            return o;
        }
        String answer = PyNet.call("nvidiator.updateClient", "checkJson",
                BuildConfig.VERSION_NAME, abi(), feed);
        if (answer == null || answer.trim().isEmpty()) {
            return state(UpdateAnswer.UNREADABLE, "no answer");
        }
        JSONObject o;
        try {
            o = new JSONObject(answer);
        } catch (Exception e) {
            return state(UpdateAnswer.UNREADABLE, "an answer that could not be read");
        }
        String error = o.optString("error", "");
        String st = UpdateAnswer.state(true, true, !error.isEmpty(), o.optBoolean("available", false));
        try {
            o.put("state", st);
        } catch (Exception ignored) {
        }
        return o;
    }

    /** An answer object carrying only a state and a reason, for the checks that never ran. */
    private static JSONObject state(String st, String reason) {
        JSONObject o = new JSONObject();
        try {
            o.put("state", st);
            o.put("error", reason);
        } catch (Exception ignored) {
        }
        return o;
    }

    /**
     * Waits up to {@link #CORE_WAIT_MS} for the Python core. The update client is Python, so a
     * check asked for a second after the app starts has nothing to ask yet: without this wait the
     * screen said "up to date" because the call returned nothing, which is the one answer it must
     * never give without having looked.
     */
    static boolean waitForCore(Context c) {
        long end = System.currentTimeMillis() + CORE_WAIT_MS;
        while (true) {
            if (NvdaPy.ensure(c)) return true;
            if (System.currentTimeMillis() >= end) return NvdaPy.ready();
            try {
                Thread.sleep(500);
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                return NvdaPy.ready();
            }
        }
    }

    /**
     * The channel this install follows: what the release job recorded when it built this APK, and
     * for a build made by hand, worked out from its own version. Nothing to choose, and no setting
     * that could disagree. A version with no prerelease part is stable; -dev.N, -beta.N and -rc.N
     * are the other three. Each channel has its own signing key and its own update path, so
     * this is the only thing that decides which releases and which patches this install can see.
     */
    static String channel() {
        // What the release job recorded when it built this APK, which is the truth About has to
        // show with no network: a build on the dev line published as a pre-release is dev, and the
        // version string alone cannot say whether it was published at all.
        if (BuildConfig.PUBLISHED_CHANNEL != null && !BuildConfig.PUBLISHED_CHANNEL.isEmpty()) {
            return BuildConfig.PUBLISHED_CHANNEL;
        }
        String v = BuildConfig.VERSION_NAME;
        int dash = v.indexOf('-');
        if (dash < 0) return "stable";
        String tag = v.substring(dash + 1);
        int dot = tag.indexOf('.');
        if (dot >= 0) tag = tag.substring(0, dot);
        tag = tag.toLowerCase(java.util.Locale.ROOT);
        if ("dev".equals(tag) || "nightly".equals(tag)) return "dev";
        if ("beta".equals(tag)) return "beta";
        return "rc";
    }

    /** Where the patches for this install's channel live: one path per channel on the host. */
    static String patchesBase() {
        return BuildConfig.PATCHES_BASE;
    }

    /** The channel in the words the screens and the release notes use. */
    static String channelName(Context c, String channel) {
        int id = R.string.update_channel_stable;
        if ("dev".equals(channel)) id = R.string.update_channel_dev;
        else if ("beta".equals(channel)) id = R.string.update_channel_beta;
        else if ("rc".equals(channel)) id = R.string.update_channel_rc;
        return c.getString(id);
    }

    static boolean dismissed(Context c, String version) {
        return version != null && !version.isEmpty() && version.equals(Prefs.s(c, DISMISSED, ""));
    }

    static void dismiss(Context c, String version) {
        Prefs.put(c, DISMISSED, version == null ? "" : version);
    }
}
