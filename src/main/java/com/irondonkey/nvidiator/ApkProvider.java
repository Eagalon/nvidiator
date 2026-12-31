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

    /**
     * Where downloaded updates are kept. Not the cache.
     *
     * It was the cache until 31 December 2026, with a comment saying Android may clear it - and on a
     * real phone Android did: the app wrote the file, checked its size and its signature, handed the
     * installer a content URI for it, and the provider was then asked for a file that was no longer
     * there. The installer reports that as "There was a problem parsing the package", which points
     * at the APK when the fault is that the APK had been deleted underneath it. A cache is exactly
     * what the system trims when storage is tight, and a phone updating is a phone whose storage may
     * well be tight.
     *
     * Files here are the app's own: the system does not trim them, and this app removes the old ones
     * when it starts a new download (see clean()).
     */
    static File dir(Context c) {
        // Pinned to one storage area, explicitly. The app moves its own base context to the
        // device-protected one (NvidiatorApp.attachBaseContext) so the reader works before the first
        // unlock, and on 31 December 2026 the provider and the screen were given contexts from
        // different areas: the app wrote the update to /data/user/0/<pkg>/files/apk and the provider
        // looked in /data/user_de/0/<pkg>/files/apk, which was empty. The installer was told the file
        // did not exist, and it says that as "There was a problem parsing the package".
        //
        // An update is only ever installed with the phone unlocked, so the ordinary area is where it
        // belongs - and both sides ask for it the same way, so they cannot disagree again.
        // The application's own files area, asked for the same way by whoever writes and whoever
        // reads: the app moves that area to the device-protected storage in
        // NvidiatorApp.attachBaseContext, and a component can be handed a context from either area,
        // so the folder is derived from the application rather than from whichever context arrives.
        Context app = null;
        try {
            app = c.getApplicationContext();
        } catch (Throwable ignored) {
        }
        Context base = app != null ? app : c;
        File d = new File(base.getFilesDir(), "apk");
        //noinspection ResultOfMethodCallIgnored
        d.mkdirs();
        return d;
    }

    /** Removes every update file in the folder except the one named, so a new download does not sit
     *  beside an old one and two 85 MB files do not accumulate. */
    static void clean(Context c, String keep) {
        File[] files = dir(c).listFiles();
        if (files == null) return;
        for (File f : files) {
            if (keep != null && keep.equals(f.getName())) continue;
            //noinspection ResultOfMethodCallIgnored
            f.delete();
        }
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
        // The folder is logged as well as the URI: the app writes the file through one context and
        // the provider reads it through another, and when they disagree the only visible symptom is
        // "There was a problem parsing the package" at the installer.
        Context ctx = getContext();
        Log.i(TAG, "APK-OPEN: " + uri + " mode=" + mode + " dir="
                + (ctx == null ? "no context" : dir(ctx).getAbsolutePath()));
        File f;
        try {
            f = fileFor(uri);
        } catch (FileNotFoundException e) {
            Log.w(TAG, "APK-OPEN: refused (" + e.getMessage() + ") for " + uri
                    + " in " + (ctx == null ? "no context" : dir(ctx).getAbsolutePath())
                    + "; that folder holds: " + listDir(ctx));
            throw e;
        }
        Log.i(TAG, "APK-OPEN: serving " + f.getAbsolutePath() + " (" + f.length() + " bytes)");
        return ParcelFileDescriptor.open(f, ParcelFileDescriptor.MODE_READ_ONLY);
    }

    /** What is actually in the folder, for the log line above. Never throws. */
    private static String listDir(Context c) {
        if (c == null) return "nothing";
        String[] names = dir(c).list();
        if (names == null || names.length == 0) return "nothing";
        StringBuilder b = new StringBuilder();
        for (String n : names) {
            if (b.length() > 0) b.append(", ");
            b.append(n);
        }
        return b.toString();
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
