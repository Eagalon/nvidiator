// Nvidiator Android: debug builds only.
// A startable door for the screens a device test has to open by intent. All of them are
// android:exported="false" in the app on purpose, so an installed test build needs a way in that
// the shell can use. It exists only in the debug variant (src/debug), forwards every extra it was
// given, and finishes at once. The release manifest has no such activity.
//   --es target update   opens Check for updates
//   --es target about    opens About, which is what a screenshot of that screen needs
//   --es target core     starts the Python core and nothing else, then finishes
//   anything else        opens Report a bug (or Send feedback, from --es kind)
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.util.Log;

public class DebugTrampoline extends Activity {
    private static final String TAG = "NvidiatorTrampoline";

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        String target = getIntent().getStringExtra("target");
        boolean update = "update".equals(target);
        boolean about = "about".equals(target);
        if ("crash".equals(target)) {
            // A crash on purpose, so the crash report can be proved on a device instead of hoped
            // for. Off the main thread, a moment later, so this door finishes first and the crash
            // arrives with the app running normally rather than during a screen transition.
            Log.i(TAG, "TRAMPOLINE: crashing on purpose");
            final String why = getIntent().getStringExtra("why");
            new Thread(() -> {
                try {
                    Thread.sleep(400);
                } catch (InterruptedException ignored) {
                }
                throw new RuntimeException(why == null || why.isEmpty()
                        ? "Deliberate crash from the debug door, for the crash report check" : why);
            }, "trampoline-crash").start();
            finish();
            return;
        }
        if ("core".equals(target)) {
            // Launching the app does not start Python: on a phone the accessibility service does
            // that when the reader is turned on, and the screens that need it start it themselves.
            // A test that needs the core has to ask for it, and this is the door to ask through.
            Log.i(TAG, "TRAMPOLINE: starting the Python core");
            new Thread(() -> {
                boolean ok = NvdaPy.ensure(getApplicationContext());
                Log.i(TAG, "TRAMPOLINE: core " + (ok ? "ready" : "did not start"));
            }, "trampoline-core").start();
            finish();
            return;
        }
        Intent i = new Intent(this,
                update ? UpdateActivity.class : about ? AboutActivity.class : ReportActivity.class);
        if (getIntent().getExtras() != null) i.putExtras(getIntent().getExtras());
        if (update) {
            i.putExtra("autoupdate", getIntent().getBooleanExtra("autoupdate", true));
        } else if (!about) {
            // Set them here as well as passing them through: a test that starts this door should
            // not depend on whether an extra survived a hand-off.
            String kind = getIntent().getStringExtra(ReportActivity.EXTRA_KIND);
            i.putExtra(ReportActivity.EXTRA_KIND, kind == null ? "bug" : kind);
            // Default false, not true: a launch that does not say "file this" must not file. With
            // true here, every emulator run that opened the report screen filed a real ticket,
            // because an extra that failed to arrive reads exactly like an extra that said yes.
            i.putExtra("autosend", getIntent().getBooleanExtra("autosend", false));
        }
        Log.i(TAG, "TRAMPOLINE: starting "
                + (update ? "the update screen" : about ? "the About screen" : "the report screen"));
        startActivity(i);
        finish();
    }
}
