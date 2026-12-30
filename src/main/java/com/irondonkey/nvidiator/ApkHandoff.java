// Nvidiator Android: the one place that hands an APK to Android's installer.
// Android 7 and later will not install from a file:// path, so the file is served by ApkProvider over
// content:// with a read grant for whoever opens it.
//
// Why this is one place: on 30 December 2026 a phone was offered an update, downloaded it, and the
// installer answered "There was a problem parsing the package." The file was the published APK, byte
// for byte. The installer had opened the content URI and failed to read it - its staging screen logs
// the failure in openAssetFileDescriptor - so the fault was in what the intent carried, not in the
// file. Two copies of this intent existed, one on the update screen and one in the download service,
// and both were missing the clip that carries the grant: on recent Android the permission travels
// with the intent's ClipData as well as its data, and an installer that stages the file and then asks
// for it again needs both. Now there is one builder, it sets both, and a device check installs
// through it.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.content.ClipData;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;

import java.io.File;

final class ApkHandoff {
    static final String MIME = "application/vnd.android.package-archive";

    private ApkHandoff() {}

    /** ACTION_VIEW at the installer, with the file behind a content URI and the read grant on both
     *  the data and the clip. */
    static Intent intent(Context c, File apk) {
        Uri uri = ApkProvider.uriFor(apk);
        Intent i = new Intent(Intent.ACTION_VIEW)
                .setDataAndType(uri, MIME)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
        // Not chained: setClipData returns void.
        i.setClipData(ClipData.newRawUri(apk.getName(), uri));
        return i;
    }
}
