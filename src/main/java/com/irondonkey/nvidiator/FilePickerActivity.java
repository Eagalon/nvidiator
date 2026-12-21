// Nvidiator Android: opens Android's file picker for an add-on's wx.FileDialog. The
// chosen file is copied into the app's private storage and handed back to Python.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
package com.irondonkey.nvidiator;

import android.app.Activity;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.os.Bundle;
import android.provider.OpenableColumns;

public class FilePickerActivity extends Activity {

    private String token = "";

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        token = getIntent() == null ? "" : getIntent().getStringExtra("token");
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        i.addCategory(Intent.CATEGORY_OPENABLE);
        // No MIME filter: restricting the types made the picker's own list and its
        // results line disagree (files in the grid, "no results" in the text).
        i.setType("*/*");
        try {
            startActivityForResult(i, 71);
        } catch (Throwable t) {
            done("");
        }
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        String out = "";
        if (req == 71 && res == RESULT_OK && data != null && data.getData() != null) {
            try {
                Uri u = data.getData();
                String name = "game.exe";
                try (Cursor c = getContentResolver().query(u, null, null, null, null)) {
                    if (c != null && c.moveToFirst()) {
                        int idx = c.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                        if (idx >= 0 && c.getString(idx) != null) name = c.getString(idx);
                    }
                } catch (Throwable ignored) {
                }
                java.io.File dir = new java.io.File(getFilesDir(), "pickedFiles");
                dir.mkdirs();
                java.io.File dst = new java.io.File(dir, name);
                try (java.io.InputStream in = getContentResolver().openInputStream(u);
                     java.io.FileOutputStream fo = new java.io.FileOutputStream(dst)) {
                    byte[] buf = new byte[8192];
                    int n;
                    while ((n = in.read(buf)) > 0) fo.write(buf, 0, n);
                }
                out = dst.getAbsolutePath();
            } catch (Throwable t) {
                out = "";
            }
        }
        done(out);
    }

    private void done(String path) {
        final String p = path;
        // A wx.FileDialog is waiting on this token; wake it with the picked path.
        final String tk = token == null ? "" : token;
        new Thread(() -> NvdaPy.filePicked(tk, p)).start();
        finish();
    }
}
