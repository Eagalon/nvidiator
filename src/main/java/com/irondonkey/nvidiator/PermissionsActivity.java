// Nvidiator Android: the add-on permission controller. Add-ons written for Windows ask for
// permissions a screen reader on the phone may grant: a weather add-on reads location, a
// QR add-on opens the camera... Nothing is asked at install; this screen shows each
// optional permission's state and opens the exact settings screen to grant or revoke it.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.widget.LinearLayout;

import java.util.ArrayList;
import java.util.List;

public class PermissionsActivity extends Activity {

    /** The optional permissions an add-on may need, with what it is for. */
    private static final String[][] PERMS = {
            {Manifest.permission.ACCESS_FINE_LOCATION, "accessFineLocation", "loc"},
            {Manifest.permission.ACCESS_COARSE_LOCATION, "accessCoarseLocation", "loc"},
            {Manifest.permission.ACCESS_BACKGROUND_LOCATION, "accessBackgroundLocation", "loc"},
            {Manifest.permission.CAMERA, "accessCamera", "camera"},
            {Manifest.permission.READ_CONTACTS, "accessContacts", "contacts"},
            {Manifest.permission.READ_CALENDAR, "accessCalendar", "calendar"},
            {Manifest.permission.RECORD_AUDIO, "accessMicrophone", "mic"},
            {Manifest.permission.POST_NOTIFICATIONS, "accessNotifications", "notif"},
    };

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        LinearLayout col = Ui.page(this, getString(R.string.permissions_title));
        Ui.text(this, col, getString(R.string.permissions_intro));
        for (String[] entry : PERMS) {
            String perm = entry[0];
            int labelId = getResources().getIdentifier(entry[1], "string", getPackageName());
            int whyId = getResources().getIdentifier("perm_why_" + entry[2], "string", getPackageName());
            String label = labelId != 0 ? getString(labelId) : perm;
            String why = whyId != 0 ? getString(whyId) : "";
            String state = granted(perm)
                    ? getString(R.string.permission_granted) : getString(R.string.permission_not_granted);
            Ui.button(this, col, label + " - " + state, v -> {
                if (granted(perm)) {
                    // Revoking happens in the app's own settings screen.
                    tryOpenAppDetails();
                } else {
                    request(new String[]{perm});
                }
            });
            if (!why.isEmpty()) Ui.text(this, col, why);
        }
        Ui.text(this, col, getString(R.string.permissions_note));
    }

    private boolean granted(String perm) {
        if (Build.VERSION.SDK_INT < 23) return true;
        if (perm.equals(Manifest.permission.POST_NOTIFICATIONS) && Build.VERSION.SDK_INT < 33) return true;
        if (perm.equals(Manifest.permission.ACCESS_BACKGROUND_LOCATION)) {
            // Background location rides on fine location; its grant lives in settings.
            return checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED;
        }
        return checkSelfPermission(perm) == PackageManager.PERMISSION_GRANTED;
    }

    private void request(String[] perms) {
        List<String> runtime = new ArrayList<>();
        for (String p : perms) {
            // Background location and friends cannot be asked directly: open settings.
            if (p.equals(Manifest.permission.ACCESS_BACKGROUND_LOCATION)) {
                tryOpenAppDetails();
                return;
            }
            runtime.add(p);
        }
        if (runtime.isEmpty()) return;
        try {
            requestPermissions(runtime.toArray(new String[0]), 1);
        } catch (Throwable t) {
            tryOpenAppDetails();
        }
    }

    private void tryOpenAppDetails() {
        try {
            startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                    Uri.parse("package:" + getPackageName())));
        } catch (Throwable ignored) { }
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] perms, int[] results) {
        super.onRequestPermissionsResult(code, perms, results);
        if (code != 1) return;
        boolean all = true;
        for (int r : results) if (r != PackageManager.PERMISSION_GRANTED) all = false;
        if (!all) {
            new AlertDialog.Builder(this)
                    .setMessage(R.string.permissions_denied)
                    .setPositiveButton(android.R.string.ok, null)
                    .show();
        }
        recreate();
    }
}
