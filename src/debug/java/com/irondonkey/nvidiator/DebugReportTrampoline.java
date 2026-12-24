// Nvidiator Android: debug builds only.
// A startable door for the report screen, so a device test on an emulator can file a report from
// an installed build. It exists only in the debug variant (src/debug), forwards every extra it
// was given to ReportActivity, and finishes at once. The release manifest has no such activity:
// ReportActivity stays android:exported="false" there.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.util.Log;

public class DebugReportTrampoline extends Activity {
    private static final String TAG = "NvidiatorTrampoline";

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        Intent i = new Intent(this, ReportActivity.class);
        if (getIntent().getExtras() != null) i.putExtras(getIntent().getExtras());
        // Set them here as well as passing them through: a test that starts this door should not
        // depend on whether an extra survived a hand-off.
        i.putExtra(ReportActivity.EXTRA_KIND, getIntent().getStringExtra(ReportActivity.EXTRA_KIND) == null
                ? "bug" : getIntent().getStringExtra(ReportActivity.EXTRA_KIND));
        i.putExtra("autosend", getIntent().getBooleanExtra("autosend", true));
        Log.i(TAG, "TRAMPOLINE: starting the report screen, autosend=" + i.getBooleanExtra("autosend", false));
        startActivity(i);
        finish();
    }
}
