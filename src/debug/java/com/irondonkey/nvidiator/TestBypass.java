// Nvidiator Android: the one guard a device check is allowed to lift, and only in a debug build.
// Debug builds only - this file is not in a release APK at all.
//
// The update screen stops a test run before it hands the file to the installer, because installing
// would replace the build under test. That guard is right, and it is also why a broken handoff to
// Android's installer stayed invisible for two releases: no check had ever seen the installer.
//
// So a debug build answers an extra that lets that run go on. A release build has no such class:
// src/release holds the other half of this pair, which answers false and reads nothing, so the extra
// cannot exist there even as a string.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.content.Intent;

final class TestBypass {
    /** The extra a device check sends to see the installer. Distinctive on purpose: a check reads
     *  the release APK and fails if this string is in it. */
    static final String INSTALL_EXTRA = "handofftest";

    private TestBypass() {}

    static boolean installAnyway(Intent intent) {
        return intent != null && intent.getBooleanExtra(INSTALL_EXTRA, false);
    }
}
