// Nvidiator Android: the Recovery screen, reachable from the NVDA menu whenever the reader
// is in core mode (the watchdog could not make the Python core answer). It works without
// the core: add-ons live on disk, so one can be removed - the usual cure for the add-on
// that wedged the reader - and "Reboot NVDA now" brings the full reader back.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.

package com.irondonkey.nvidiator;

import android.app.Activity;
import android.os.Bundle;
import android.widget.LinearLayout;

import java.util.ArrayList;

public class RecoveryActivity extends Activity {

    private LinearLayout root;
    private LinearLayout addonList;
    private String[] names = new String[0];

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        root = Ui.page(this, getString(R.string.recovery_title));
        Ui.text(this, root, getString(R.string.recovery_intro));
        addonList = new LinearLayout(this);
        addonList.setOrientation(LinearLayout.VERTICAL);
        root.addView(addonList);
        fill();
        Ui.button(this, root, getString(R.string.recovery_reboot), v -> rebootNow());
        Ui.button(this, root, getString(R.string.wx_cancel), v -> finish());
    }

    private void fill() {
        addonList.removeAllViews();
        java.io.File dir = Addons.dir(this);
        java.io.File[] kids = dir.listFiles();
        java.util.List<String> found = new ArrayList<>();
        if (kids != null) {
            for (java.io.File k : kids) {
                if (k.isDirectory() && new java.io.File(k, "manifest.ini").isFile()) found.add(k.getName());
            }
        }
        java.util.Collections.sort(found, String.CASE_INSENSITIVE_ORDER);
        names = found.toArray(new String[0]);
        if (names.length == 0) {
            Ui.text(this, addonList, getString(R.string.recovery_no_addons));
            return;
        }
        Ui.text(this, addonList, getString(R.string.recovery_pick_addon));
        for (int i = 0; i < names.length; i++) {
            final String name = names[i];
            final int idx = i;
            Ui.item(this, addonList, name, getString(R.string.recovery_remove_hint), v -> confirmRemove(name));
        }
    }

    private void confirmRemove(String name) {
        new android.app.AlertDialog.Builder(this)
                .setTitle(getString(R.string.recovery_remove_title))
                .setMessage(getString(R.string.recovery_remove_message, name))
                .setPositiveButton(getString(R.string.recovery_remove_ok), (d, w) -> {
                    boolean gone = NvidiatorService.removeAddonOnDisk(this, name);
                    String msg = gone
                            ? getString(R.string.recovery_removed, name)
                            : getString(R.string.recovery_remove_failed);
                    android.widget.Toast.makeText(this, msg, android.widget.Toast.LENGTH_LONG).show();
                    NvidiatorService s = NvidiatorService.get();
                    if (s != null) s.speak(msg);
                    fill();
                })
                .setNegativeButton(getString(R.string.wx_cancel), null)
                .show();
    }

    private void rebootNow() {
        NvidiatorService s = NvidiatorService.get();
        if (s == null) {
            finish();
            return;
        }
        s.exitCoreMode();
        finish();
    }
}
