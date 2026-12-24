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

public class DebugReportTrampoline extends Activity {
    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        Intent i = new Intent(this, ReportActivity.class);
        if (getIntent().getExtras() != null) i.putExtras(getIntent().getExtras());
        startActivity(i);
        finish();
    }
}
