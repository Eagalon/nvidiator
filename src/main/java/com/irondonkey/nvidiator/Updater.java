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
    /** A launch check runs at most this often; a manual check always runs. */
    static final long LAUNCH_INTERVAL_MS = 6L * 60 * 60 * 1000;

    private Updater() {}

    /** The ABI to take the APK for: the phone's first supported one, which is its native one. */
    static String abi() {
        String[] all = Build.SUPPORTED_ABIS;
        return all == null || all.length == 0 ? "" : all[0];
    }

    static JSONObject check(Context c) {
        return check(c, BuildConfig.RELEASES_API);
    }

    /** Blocks: call on a worker thread. Always returns an object, with "error" when it failed. */
    static JSONObject check(Context c, String feed) {
        NvdaPy.ensure(c);
        String answer = PyNet.call("nvidiator.updateClient", "checkJson",
                BuildConfig.VERSION_NAME, abi(), feed);
        try {
            return new JSONObject(answer == null ? "{\"error\":\"no answer\"}" : answer);
        } catch (Exception e) {
            return new JSONObject();
        }
    }

    /**
     * The channel this install follows, worked out from its own version: nothing to choose, and no
     * setting that could disagree. A version with no prerelease part is stable; -dev.N, -beta.N and
     * -rc.N are the other three. Each channel has its own signing key and its own update path, so
     * this is the only thing that decides which releases and which patches this install can see.
     */
    static String channel() {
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
