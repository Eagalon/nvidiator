// Nvidiator Android: calls one function in a Python module of this app and returns its answer.
// The network clients (reportClient, updateClient) live in Python so they can be tested on a
// computer; this is the one place the screens reach them, and it never throws: a failure is a
// null answer the screen turns into words.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.util.Log;

import com.chaquo.python.PyObject;

final class PyNet {
    private static final String TAG = "Nvidiator";

    private PyNet() {}

    static String call(String module, String fn, Object... args) {
        try {
            PyObject m = NvdaPy.module(module);
            if (m == null) return null;
            PyObject r = m.callAttr(fn, args);
            return r == null ? null : r.toString();
        } catch (Throwable t) {
            Log.w(TAG, module + "." + fn + " failed", t);
            return null;
        }
    }
}
