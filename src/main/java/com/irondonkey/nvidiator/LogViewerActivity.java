// Nvidiator Android: NVDA's log viewer (gui/logViewer.py), opened from NVDA menu > Tools > View log.
// It shows this session's NVDA log: add-ons loading, their errors and warnings.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.os.Bundle;
import android.util.TypedValue;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

public class LogViewerActivity extends Activity {
    private TextView log;
    private ScrollView scroller;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        String title = UiText.get(this, "logViewerTitle");
        setTitle(title);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Ui.BG);
        int p = Ui.dp(this, 16);
        root.setPadding(p, p, p, p);
        Ui.heading(this, root, title, 24);
        scroller = new ScrollView(this);
        log = new TextView(this);
        log.setTextColor(Ui.FG);
        log.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        log.setTextIsSelectable(true);
        log.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_NONE);
        scroller.addView(log);
        root.addView(scroller, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.VERTICAL);
        root.addView(row);
        Ui.button(this, row, getString(R.string.log_refresh), v -> load());
        Ui.button(this, row, getString(R.string.log_copy), v -> {
            ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
            if (cm != null) cm.setPrimaryClip(ClipData.newPlainText("NVDA log", log.getText()));
            Ui.speak(getString(R.string.log_copied));
        });
        Ui.button(this, row, UiText.get(this, "close"), v -> finish());
        setContentView(root);
        load();
    }

    private void load() {
        new Thread(() -> {
            String text = "";
            try {
                NvdaPy.ensure(this);
                text = NvdaPy.logText();
            } catch (Throwable ignored) {
            }
            final String t = text == null || text.isEmpty() ? getString(R.string.log_empty) : text;
            runOnUiThread(() -> {
                log.setText(t);
                scroller.post(() -> scroller.fullScroll(View.FOCUS_DOWN));
            });
        }).start();
    }
}
