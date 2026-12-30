// Nvidiator Android: hands a downloaded update APK to Android's package installer.
// Android 7 and later will not install from a file:// path, so the downloaded file is served
// from here over content:// with a read grant for the installer only. Nothing else can read it:
// the provider is not exported, and only names directly under the app's own apk folder resolve.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.provider.OpenableColumns;
import android.util.Log;
import android.net.Uri;
import android.os.ParcelFileDescriptor;

import java.io.File;
import java.io.FileNotFoundException;

public class ApkProvider extends ContentProvider {
    private static final String TAG = "NvidiatorApk";
    static final String AUTHORITY = BuildConfig.APPLICATION_ID + ".apk";

    /** Where downloaded updates are kept: the app's cache, so Android may clear them. */
    static File dir(Context c) {
        File d = new File(c.getCacheDir(), "apk");
        //noinspection ResultOfMethodCallIgnored
        d.mkdirs();
        return d;
    }

    static Uri uriFor(File f) {
        return new Uri.Builder().scheme("content").authority(AUTHORITY).appendPath(f.getName()).build();
    }

    @Override
    public boolean onCreate() {
        return true;
    }

    @Override
    public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        // Logged because the installer's own failure to read this is reported to the person as
        // "There was a problem parsing the package", which says nothing about who could not read
        // what. This line is the difference between the installer never reaching us and us saying
        // the file is not here.
        Log.i(TAG, "APK-OPEN: " + uri + " mode=" + mode);
        File f;
        try {
            f = fileFor(uri);
        } catch (FileNotFoundException e) {
            Log.w(TAG, "APK-OPEN: refused, no such update file for " + uri);
            throw e;
        }
        Log.i(TAG, "APK-OPEN: serving " + f.getAbsolutePath() + " (" + f.length() + " bytes)");
        return ParcelFileDescriptor.open(f, ParcelFileDescriptor.MODE_READ_ONLY);
    }

    /** The file this URI names, refusing anything that is not a plain name in the apk folder. */
    private File fileFor(Uri uri) throws FileNotFoundException {
        String name = uri.getLastPathSegment();
        if (name == null || name.isEmpty() || name.contains("/") || name.contains("..")) {
            throw new FileNotFoundException("not an update file");
        }
        Context c = getContext();
        if (c == null) throw new FileNotFoundException("no context");
        File f = new File(dir(c), name);
        if (!f.isFile()) throw new FileNotFoundException(name);
        return f;
    }

    @Override
    public String getType(Uri uri) {
        return "application/vnd.android.package-archive";
    }

    /**
     * The name and the size of the file, which is what an installer asks for before it stages one.
     * A null cursor used to be returned here; an installer that reads it without checking gets
     * nothing to work with, and the failure surfaces as a package that cannot be parsed.
     */
    @Override
    public Cursor query(Uri uri, String[] projection, String selection, String[] selectionArgs, String sortOrder) {
        File f;
        try {
            f = fileFor(uri);
        } catch (FileNotFoundException e) {
            return null;
        }
        String[] columns = projection == null
                ? new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE}
                : projection;
        MatrixCursor c = new MatrixCursor(columns, 1);
        Object[] row = new Object[columns.length];
        for (int i = 0; i < columns.length; i++) {
            if (OpenableColumns.SIZE.equals(columns[i])) row[i] = f.length();
            else row[i] = f.getName();
        }
        c.addRow(row);
        return c;
    }

    @Override
    public Uri insert(Uri uri, ContentValues values) {
        return null;
    }

    @Override
    public int delete(Uri uri, String selection, String[] selectionArgs) {
        return 0;
    }

    @Override
    public int update(Uri uri, ContentValues values, String selection, String[] selectionArgs) {
        return 0;
    }
}
