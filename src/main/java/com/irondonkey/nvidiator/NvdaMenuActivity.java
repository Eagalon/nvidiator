// Nvidiator Android: the Nvidiator menu in its own screen, used inside the app.
// The menu itself is NvdaMenu; over other apps the screen reader draws the same menu.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import android.widget.LinearLayout;

public class NvdaMenuActivity extends Activity implements NvdaMenu.Host {
    /** The menu on screen right now, so the service can tell whether the gesture opened it. */
    static java.lang.ref.WeakReference<NvdaMenuActivity> live =
            new java.lang.ref.WeakReference<>(null);

    /** Every menu page on screen, so choosing an entry closes the whole menu as NVDA does. */
    private static final java.util.List<java.lang.ref.WeakReference<NvdaMenuActivity>> pages =
            new java.util.ArrayList<>();

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        live = new java.lang.ref.WeakReference<>(this);
        pages.add(new java.lang.ref.WeakReference<>(this));
        Intent in = getIntent();
        new NvdaMenu(this).build(in.getStringExtra("section"), in.getStringExtra("title"), in.getStringExtra("rows"));
    }

    static boolean showing() {
        NvdaMenuActivity a = live.get();
        return a != null && !a.isFinishing() && !a.isDestroyed();
    }

    static void closeAllPages() {
        for (java.lang.ref.WeakReference<NvdaMenuActivity> r : new java.util.ArrayList<>(pages)) {
            NvdaMenuActivity a = r.get();
            if (a != null && !a.isFinishing()) a.finish();
        }
        pages.clear();
    }

    @Override public Context ctx() { return this; }
    @Override public LinearLayout page(String title) { return Ui.page(this, title); }
    @Override public void sub(String section, String title, String rows) {
        Intent i = new Intent(this, NvdaMenuActivity.class);
        i.putExtra("section", section);
        if (title != null) i.putExtra("title", title);
        if (rows != null) i.putExtra("rows", rows);
        startActivity(i);
    }
    @Override public void back() { finish(); }
    @Override public void closeAll() { closeAllPages(); }
    @Override public void openAndClose(Intent i) {
        startActivity(i);
        closeAllPages();
    }
    @Override public boolean gone() { return isFinishing() || isDestroyed(); }
    @Override public void ui(Runnable r) { runOnUiThread(r); }

    @Override
    protected void onDestroy() {
        for (java.util.Iterator<java.lang.ref.WeakReference<NvdaMenuActivity>> it = pages.iterator(); it.hasNext(); ) {
            NvdaMenuActivity a = it.next().get();
            if (a == null || a == this) it.remove();
        }
        // Bug fix (7.5): the service took a closed menu for an open one and did nothing.
        if (live.get() == this) live = new java.lang.ref.WeakReference<>(null);
        super.onDestroy();
    }
}
