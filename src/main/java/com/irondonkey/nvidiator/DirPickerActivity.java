// Nvidiator Android: opens Android's directory picker (Storage Access Framework) for a
// wx.DirDialog. The picked folder's content URI - the address Android gives for it - is
// handed back to Python through the same bridge the file picker uses.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
package com.irondonkey.nvidiator;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;

public class DirPickerActivity extends Activity {

    private String token = "";

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        token = getIntent() == null ? "" : getIntent().getStringExtra("token");
        launchSystemTreePicker();
    }

    private void launchSystemTreePicker() {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
        try {
            startActivityForResult(i, 82);
        } catch (Throwable t) {
            done("");
        }
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        String out = "";
        if (req == 82 && res == RESULT_OK && data != null && data.getData() != null) {
            Uri u = data.getData();
            try {
                // Persist the permission for this session, so the add-on can actually
                // read from the folder afterwards.
                getContentResolver().takePersistableUriPermission(
                        u, Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
            } catch (Throwable ignored) {
            }
            // Add-ons need a real folder path, not a content address. Use the real path when
            // the phone lets this app read it; else copy the folder (up to a size limit) into
            // the app's private storage and hand that path over.
            final Uri tree = u;
            new Thread(() -> {
                String real = "";
                try { real = resolveTree(tree); } catch (Throwable t) { real = ""; }
                final String r = real.isEmpty() ? tree.toString() : real;
                runOnUiThread(() -> done(r));
            }).start();
            return;
        }
        done(out);
    }

    private String resolveTree(Uri tree) throws Exception {
        String docId = android.provider.DocumentsContract.getTreeDocumentId(tree);
        if (docId != null && docId.startsWith("primary:")) {
            java.io.File f = new java.io.File(android.os.Environment.getExternalStorageDirectory(), docId.substring(8));
            if (f.isDirectory() && f.canRead() && f.listFiles() != null) return f.getAbsolutePath();
        }
        String name = docId == null ? "folder" : docId.replaceAll("[^A-Za-z0-9._-]", "_");
        java.io.File dst = new java.io.File(new java.io.File(getFilesDir(), "pickedDirs"), name);
        dst.mkdirs();
        int[] budget = {3000};
        long[] bytes = {300L * 1024 * 1024};
        Uri root = android.provider.DocumentsContract.buildDocumentUriUsingTree(tree, docId);
        copyTree(tree, docId, dst, budget, bytes);
        return dst.getAbsolutePath();
    }

    private void copyTree(Uri tree, String docId, java.io.File dst, int[] budget, long[] bytes) throws Exception {
        Uri children = android.provider.DocumentsContract.buildChildDocumentsUriUsingTree(tree, docId);
        try (android.database.Cursor c = getContentResolver().query(children, new String[]{
                android.provider.DocumentsContract.Document.COLUMN_DOCUMENT_ID,
                android.provider.DocumentsContract.Document.COLUMN_DISPLAY_NAME,
                android.provider.DocumentsContract.Document.COLUMN_MIME_TYPE,
                android.provider.DocumentsContract.Document.COLUMN_SIZE}, null, null, null)) {
            if (c == null) return;
            while (c.moveToNext() && budget[0] > 0) {
                String id = c.getString(0), nm = c.getString(1).replace('/', '_'), mime = c.getString(2);
                long size = c.isNull(3) ? 0 : c.getLong(3);
                java.io.File out = new java.io.File(dst, nm);
                if (android.provider.DocumentsContract.Document.MIME_TYPE_DIR.equals(mime)) {
                    out.mkdirs();
                    copyTree(tree, id, out, budget, bytes);
                } else if (bytes[0] - size >= 0) {
                    budget[0]--;
                    bytes[0] -= size;
                    Uri doc = android.provider.DocumentsContract.buildDocumentUriUsingTree(tree, id);
                    try (java.io.InputStream in = getContentResolver().openInputStream(doc);
                         java.io.FileOutputStream fo = new java.io.FileOutputStream(out)) {
                        byte[] buf = new byte[16384];
                        int n;
                        while ((n = in.read(buf)) > 0) fo.write(buf, 0, n);
                    }
                }
            }
        }
    }

    private void done(String uri) {
        final String p = uri;
        if (token != null && !token.isEmpty()) {
            new Thread(() -> NvdaPy.filePicked(token, p)).start();
        }
        finish();
    }
}
