// Nvidiator Android: the release half of the test bypass.
//
// A device check is allowed to let a run go on to Android's installer, which the update screen
// otherwise refuses because installing would replace the build under test. That allowance is a
// debug-build thing and must not exist in a release build at all - not merely be unread.
//
// So this class is the release answer, and it is a constant: no extra is read, no string that names
// one is compiled in, and the branch in the update screen can never be taken. A test reads the
// release APK and fails if the debug side's marker appears in it.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.content.Intent;

final class TestBypass {
    private TestBypass() {}

    static boolean installAnyway(Intent intent) {
        return false;
    }
}
