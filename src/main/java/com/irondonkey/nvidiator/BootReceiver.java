// Nvidiator Android: an unofficial Android port of NVDA's sound and feel.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

/** Direct Boot events. LOCKED_BOOT_COMPLETED arrives before the first unlock (only
 *  device-protected storage works then); USER_UNLOCKED and BOOT_COMPLETED arrive after it. */
public class BootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        String a = intent == null ? "" : intent.getAction();
        Log.i("Nvidiator", "boot event " + a);
        NvidiatorService s = NvidiatorService.get();
        if (Intent.ACTION_LOCKED_BOOT_COMPLETED.equals(a)) {
            if (s != null) s.onLockedBoot();
        } else if (Intent.ACTION_BOOT_COMPLETED.equals(a) || Intent.ACTION_USER_UNLOCKED.equals(a)) {
            NvidiatorApp.migrateIfUnlocked(context.getApplicationContext());
            if (s != null) s.onUserUnlockedPublic();
        }
    }
}
