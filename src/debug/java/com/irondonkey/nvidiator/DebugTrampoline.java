// Nvidiator Android: debug builds only.
// A startable door for the screens a device test has to open by intent. All of them are
// android:exported="false" in the app on purpose, so an installed test build needs a way in that
// the shell can use. It exists only in the debug variant (src/debug), forwards every extra it was
// given, and finishes at once. The release manifest has no such activity.
//   --es target update   opens Check for updates
//   --es target about    opens About, which is what a screenshot of that screen needs
//   --es target core     starts the Python core and nothing else, then finishes
//   --es target settings opens Settings
//   --es target main     opens the app's main screen
//   --es target a11ydump dumps the active window's accessibility tree into the log (tag NvidiatorA11y)
//   --es target installaddon  installs one add-on packed in the app: --es file navSounds.nvda-addon
//   --es target setpref  writes one preference: --es key, --es value
//   --es target dumpprefs reads preferences back into the log: --es keys a,b,c
//   anything else        opens Report a bug (or Send feedback, from --es kind)
// Any target also takes --ez noCore true, which keeps the Python core from starting in this
// process: the screens then see no core at all, which is what a slow or failed core looks like.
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
        handle(getIntent());
    }

    /**
     * A start that lands on a door which is already on top is delivered here, not to onCreate, and
     * the first version of this class did everything in onCreate: the second and later starts of a
     * check were accepted by Android, logged as "delivered to currently running top-most instance",
     * and then did nothing at all. Every check that uses the door twice in a row was reading that
     * silence as the app's.
     */
    @Override
    protected void onNewIntent(android.content.Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        handle(intent);
    }

    /** One start of the door, whichever way it arrived. */
    private void handle(android.content.Intent intent) {
        String target = intent.getStringExtra("target");
        boolean update = "update".equals(target);
        boolean about = "about".equals(target);
        boolean settings = "settings".equals(target);
        boolean main = "main".equals(target);
        if (intent.getBooleanExtra("noCore", false)) {
            NvdaPy.coreOffForTest = true;
            Log.i(TAG, "TRAMPOLINE: the core will not start in this process, as asked");
        }
        if ("a11ydump".equals(target)) {
            // The screen that matters is the one under this door, and the tree a screen reader reads
            // only exists while a reader is on. Two things follow, both learned from the first run
            // of this: the door does not finish at once, because a finished activity leaves an empty
            // process and the emulator kills it before the wait is over - the dump then logs nothing
            // at all, which is exactly what happened; and it says plainly when the app's service is
            // not connected, rather than leaving the check to guess at silence.
            Log.i(TAG, "TRAMPOLINE: dumping the accessibility tree in a moment");
            moveTaskToBack(true);
            new Thread(() -> {
                try {
                    Thread.sleep(2500);
                } catch (InterruptedException ignored) {
                }
                String dump;
                NvidiatorService svc = NvidiatorService.get();
                if (svc == null) {
                    dump = "A11Y: the app's accessibility service is not connected, so there is no "
                            + "tree to read. A reader has to be on for a screen reader's view of the "
                            + "screen to exist.";
                } else {
                    try {
                        dump = A11yDump.capture(svc.getRootInActiveWindow(), 400);
                    } catch (Throwable t) {
                        dump = "A11Y: the tree could not be read: " + t;
                    }
                }
                for (String line : dump.split("\n")) Log.i(A11yDump.TAG, line);
                runOnUiThread(this::finish);
            }, "trampoline-a11y").start();
            return;
        }
        if ("speech".equals(target)) {
            // The last things the app said, as text. A device check cannot hear a voice, and the
            // boundary and wrap lines are speech: this is how a check reads what was said instead
            // of inferring it from a screen that looks the same either way.
            try {
                java.util.List<String> lines = SpeechHistory.snapshot();
                int from = Math.max(0, lines.size() - 20);
                for (int i = from; i < lines.size(); i++) {
                    Log.i(TAG, "SPEECH-LINE: " + lines.get(i));
                }
                Log.i(TAG, "SPEECH-LINES: " + lines.size());
            } catch (Throwable t) {
                Log.i(TAG, "SPEECH-ERROR: " + t);
            }
            finish();
            return;
        }
        if ("addons".equals(target)) {
            // What the app knows about its add-ons, in its own words. A missing settings panel has two
            // very different causes - the add-on's plugin never started, or it started and registered
            // nothing - and only the app can say which one this is.
            new Thread(() -> {
                try {
                    NvdaPy.ensure(getApplicationContext());
                    Addons.start(getApplicationContext());
                    String s = NvdaPy.module("nvidiator.bridge").callAttr("addonStatus").toString();
                    Log.i(TAG, "TRAMPOLINE: ADDONS " + s);
                } catch (Throwable t) {
                    Log.i(TAG, "TRAMPOLINE: ADDONS-ERROR " + t);
                }
            }, "trampoline-addons").start();
            finish();
            return;
        }
        if ("panelbyname".equals(target)) {
            // Opens one add-on's settings panel exactly the way the app does, and logs what the
            // bridge answered. A device check cannot tell "the panel did not open" from "the panel
            // opened and the check read the wrong window"; this is the app's own answer to that.
            final String title = getIntent().getStringExtra("title");
            new Thread(() -> {
                try {
                    NvdaPy.ensure(getApplicationContext());
                    String panels = NvdaPy.module("nvidiator.bridge").callAttr("addonSettingsPanels").toString();
                    org.json.JSONArray a = new org.json.JSONArray(panels == null ? "[]" : panels);
                    int index = -1;
                    for (int i = 0; i < a.length(); i++) {
                        org.json.JSONObject o = a.getJSONObject(i);
                        if (title != null && title.equalsIgnoreCase(o.optString("title"))) {
                            index = o.optInt("id", -1);
                            break;
                        }
                    }
                    StringBuilder titles = new StringBuilder();
                    for (int i = 0; i < a.length(); i++) {
                        if (i > 0) titles.append(" | ");
                        titles.append(a.getJSONObject(i).optString("title"));
                    }
                    Log.i(TAG, "TRAMPOLINE: PANEL-TITLES " + titles);
                    Log.i(TAG, "TRAMPOLINE: PANEL-INDEX " + index + " for " + title);
                    if (index < 0) {
                        Log.i(TAG, "TRAMPOLINE: PANEL-RESULT no panel is registered under that title");
                    } else {
                        Object r = NvdaPy.module("nvidiator.bridge").callAttr("showAddonSettingsPanel", index);
                        Log.i(TAG, "TRAMPOLINE: PANEL-RESULT " + r);
                    }
                } catch (Throwable t) {
                    Log.i(TAG, "TRAMPOLINE: PANEL-ERROR " + t);
                }
            }, "trampoline-panel").start();
            finish();
            return;
        }
        if ("installaddon".equals(target)) {
            // The add-on library is packed into the app, so a device test needs no store and no
            // network to get a real add-on with a real settings panel onto the device.
            final String file = getIntent().getStringExtra("file");
            if (file == null || file.isEmpty()) {
                Log.i(TAG, "TRAMPOLINE: installaddon needs a file");
                finish();
                return;
            }
            new Thread(() -> {
                try {
                    NvdaPy.ensure(getApplicationContext());
                    // installBundle needs the add-on handler to have initialised: without this it
                    // fails with "expected str, bytes or os.PathLike object, not NoneType", which
                    // is what the first device run hit.
                    Addons.start(getApplicationContext());
                    java.io.File f = new java.io.File(getCacheDir(), "door-" + file);
                    try (java.io.InputStream in = getAssets().open("addonLibrary/" + file);
                         java.io.OutputStream out = new java.io.FileOutputStream(f)) {
                        byte[] buf = new byte[65536];
                        int n;
                        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                    }
                    String r = Addons.install(f.getAbsolutePath());
                    Log.i(TAG, "TRAMPOLINE: ADDON-INSTALLED " + file + " " + r);
                } catch (Throwable t) {
                    Log.i(TAG, "TRAMPOLINE: ADDON-FAILED " + file + " " + t);
                }
            }, "trampoline-addon").start();
            finish();
            return;
        }
        if ("setpref".equals(target)) {
            String key = getIntent().getStringExtra("key");
            String value = getIntent().getStringExtra("value");
            if (key == null || key.isEmpty()) {
                Log.i(TAG, "TRAMPOLINE: setpref needs a key");
                finish();
                return;
            }
            // commit(), not apply(): a test reads the file after this door has gone, and a write
            // still in flight when the process stops is a write the test never sees.
            boolean wrote = Prefs.get(this).edit().putString(key, value == null ? "" : value).commit();
            Log.i(TAG, "TRAMPOLINE: PREF-SET " + key + "=" + (value == null ? "" : value)
                    + " wrote=" + wrote);
            finish();
            return;
        }
        if ("setbool".equals(target)) {
            // setpref writes a string, and a preference the app reads with getBoolean cannot be set
            // through it: SharedPreferences keeps the type, so the app would see a String where it
            // asks for a boolean. The first-run welcome dialog is exactly that case, and a check
            // that needs it out of the way has no other way to say so.
            String key = getIntent().getStringExtra("key");
            String value = getIntent().getStringExtra("value");
            if (key == null || key.isEmpty()) {
                Log.i(TAG, "TRAMPOLINE: setbool needs a key");
                finish();
                return;
            }
            boolean on = value == null || value.isEmpty() || Boolean.parseBoolean(value);
            boolean wrote = Prefs.get(this).edit().putBoolean(key, on).commit();
            Log.i(TAG, "TRAMPOLINE: BOOL-SET " + key + "=" + on + " wrote=" + wrote);
            finish();
            return;
        }
        if ("dumpprefs".equals(target)) {
            String keys = getIntent().getStringExtra("keys");
            for (String k : (keys == null ? "" : keys).split(",")) {
                k = k.trim();
                if (k.isEmpty()) continue;
                Log.i(TAG, "TRAMPOLINE: PREF " + k + "=" + Prefs.s(this, k, ""));
            }
            finish();
            return;
        }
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
        if (settings && getIntent().getStringExtra("openAddonPanel") != null) {
            // An add-on's settings panel is listed by the core, so Settings has to be opened after
            // the core is up and the add-on handler has started - otherwise the panel list is empty
            // and the screen opens with no add-on category at all. This is what the app does for
            // itself at start; the door does it first and then opens the screen.
            final String panel = getIntent().getStringExtra("openAddonPanel");
            Log.i(TAG, "TRAMPOLINE: starting the core and the add-on handler before Settings");
            new Thread(() -> {
                boolean ok = NvdaPy.ensure(getApplicationContext());
                // Addons.start returns the add-ons that FAILED, not the ones that loaded - reading
                // its length as a count of started add-ons is what made "0 add-ons started" look
                // like an empty add-on directory when it only meant nothing failed. What is
                // actually installed is Addons.list(), so say that, and say the failures apart.
                int failed = Addons.start(getApplicationContext()).length();
                org.json.JSONArray installed = Addons.list();
                StringBuilder names = new StringBuilder();
                for (int i = 0; i < installed.length(); i++) {
                    org.json.JSONObject a = installed.optJSONObject(i);
                    if (a == null) continue;
                    if (names.length() > 0) names.append(", ");
                    names.append(a.optString("name", "?"));
                }
                Log.i(TAG, "TRAMPOLINE: core " + (ok ? "ready" : "did not start") + ", "
                        + installed.length() + " add-ons installed [" + names + "], "
                        + failed + " failed to load");
                runOnUiThread(() -> {
                    Intent i = new Intent(this, SettingsActivity.class);
                    if (getIntent().getExtras() != null) i.putExtras(getIntent().getExtras());
                    i.putExtra("openAddonPanel", panel);
                    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    startActivity(i);
                    finish();
                });
            }, "trampoline-panel").start();
            return;
        }
        Intent i = new Intent(this,
                update ? UpdateActivity.class
                        : about ? AboutActivity.class
                        : settings ? SettingsActivity.class
                        : main ? MainActivity.class
                        : ReportActivity.class);
        if (getIntent().getExtras() != null) i.putExtras(getIntent().getExtras());
        if (update) {
            i.putExtra("autoupdate", getIntent().getBooleanExtra("autoupdate", true));
        } else if (!about && !settings && !main) {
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
                + (update ? "the update screen"
                        : about ? "the About screen"
                        : settings ? "the settings screen"
                        : main ? "the main screen"
                        : "the report screen"));
        startActivity(i);
        finish();
    }
}
