// Nvidiator Android: the device checks' way to read the accessibility tree.
// Debug builds only. It is a broadcast receiver rather than a door activity on purpose: an activity
// has to be started, has to finish, has to be the one on top or not, and the first attempts at this
// spent three runs learning that a start can be delivered to an instance that is already there and
// ignored. A receiver has no window and no task, so the active window is whichever screen the check
// left on top, and goAsync keeps the process alive while the dump is taken.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

public final class A11yDumpReceiver extends BroadcastReceiver {
    /** The action a device check sends with `am broadcast`. */
    static final String ACTION = "com.irondonkey.nvidiator.DUMP";

    @Override
    public void onReceive(Context context, Intent intent) {
        final PendingResult pending = goAsync();
        new Thread(() -> {
            try {
                // The screen underneath has to be the one on top: the broadcast itself changes no
                // window, but the check may have started something a moment before.
                Thread.sleep(1500);
            } catch (InterruptedException ignored) {
            }
            String dump;
            NvidiatorService svc = NvidiatorService.get();
            if (svc == null) {
                dump = "A11Y: the app's accessibility service is not connected, so there is no tree "
                        + "to read. A reader has to be on for a screen reader's view of the screen "
                        + "to exist.";
            } else {
                try {
                    dump = A11yDump.capture(svc.getRootInActiveWindow(), 400);
                } catch (Throwable t) {
                    dump = "A11Y: the tree could not be read: " + t;
                }
            }
            for (String line : dump.split("\n")) Log.i(A11yDump.TAG, line);
            pending.finish();
        }, "a11y-dump").start();
    }
}
