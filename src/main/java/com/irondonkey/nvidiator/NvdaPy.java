// Nvidiator Android: starts Python (Chaquopy) and NVDA's modules, and wraps the bridge calls.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.content.Context;
import android.content.res.AssetManager;
import android.util.Log;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.Locale;

/**
 * The Python half of the screen reader: NVDA's controlTypes, characterProcessing, translations
 * and Python console, running in Chaquopy. If Python cannot start, {@link #ready()} stays false
 * and the service falls back to plain Java speech so the phone stays usable.
 */
public final class NvdaPy {
    private static final String TAG = "Nvidiator";
    private static volatile boolean ready = false;

    /** Start-path diagnostics, debug builds only: a release APK must not chatter in a user's log.
     *  Every line is prefixed "core:" so one filter shows the whole story of a start. */
    private static void debug(String message) {
        if (BuildConfig.DEBUG) Log.i(TAG, "core: " + message);
    }
    private static volatile String error = null;
    private static PyObject bridge;

    /** Gaming mode's app list lives in Java prefs; the service re-reads it on its next
     *  app change. Nothing to push to Python — a no-op hook kept for future needs. */
    public static void gameSettingsChanged() { }

    /** A pref changed on the Android settings screen: the service applies its real
     *  effect at once (ducking, sound volume, pointer speed). */
    public static void prefChanged(String key, String value) {
        NvidiatorService s = NvidiatorService.get();
        if (s != null) s.applyPref(key, value);
    }
    private static JSONObject messages = new JSONObject();
    private static String locale = "en";

    private NvdaPy() {}

    public static boolean ready() { return ready; }
    public static String error() { return error; }
    public static String locale() { return locale; }

    /** True once the watchdog declared the Python core wedged: every bridge call answers
     *  null immediately instead of queueing behind a stuck interpreter, so the reader keeps
     *  moving in core mode while recovery runs. {@link #unfreeze()} clears it. */
    private static volatile boolean frozen = false;

    public static boolean frozen() { return frozen; }

    public static void freeze() { frozen = true; }

    public static void unfreeze() { frozen = false; }

    /** The watchdog's probe: true only when the core answered within the caller's patience. */
    public static boolean ping() { boolean ok = "pong".equals(call("ping")); if (ok) lastBeat = android.os.SystemClock.uptimeMillis(); return ok; }

    /** Watchdog recovery level one: rebuild the add-on set and panels inside the running
     *  interpreter. Never call from the main thread - a wedged core answers late. */
    public static String reboot() { return call("reboot"); }

    /** Cells from the braille keyboard ("19,17,7") to text, or null when this phone cannot
     *  translate braille at all. */
    public static String brailleBackTranslate(String cellsCsv) { return call("brailleBackTranslate", cellsCsv); }
    public static void saveConfig() { call("saveConfig"); }
    public static void setLockState(boolean caps, boolean num, boolean scroll) { call("setLockState", caps, num, scroll); }
    public static boolean hasCaptureFunc() { return "true".equalsIgnoreCase(String.valueOf(call("hasCaptureFunc"))); }
    public static boolean dispatchCapturedKey(String ident, String keyName) { return "true".equalsIgnoreCase(String.valueOf(call("dispatchCapturedKey", ident, keyName))); }


    /** Debug builds only: the device test sets this to prove what the screens do when the core is
     *  not there, which on a phone happens when the core is slow or failed. Nothing in the app
     *  sets it, so a release build always starts the core. */
    static volatile boolean coreOffForTest = false;

    /** Starts Python and NVDA's modules. Safe to call from any thread, more than once. */
    public static synchronized boolean ensure(Context ctx) {
        if (coreOffForTest) {
            Log.i(TAG, "CORE-OFF: the device test asked for no core, so it was not started");
            return false;
        }
        if (ready) {
            debug("ensure: already ready, returning");
            return true;
        }
        debug("ensure: entered, ready=false, python isStarted=" + Python.isStarted());
        long began = System.currentTimeMillis();
        for (int attempt = 1; attempt <= 3 && !ready; attempt++) {
            if (attempt > 1) { try { Thread.sleep(1500); } catch (InterruptedException ignored) { } }
            ensureOnce(ctx, attempt);
        }
        debug("ensure: finished after " + (System.currentTimeMillis() - began) + "ms, ready=" + ready);
        return ready;
    }

    private static boolean ensureOnce(Context ctx, int attempt) {
        long began = System.currentTimeMillis();
        try {
            Context app = ctx.getApplicationContext();
            File appDir = extractLocaleData(app);
            debug("attempt " + attempt + ": locale data at " + appDir + " after "
                    + (System.currentTimeMillis() - began) + "ms");
            if (!Python.isStarted()) {
                debug("attempt " + attempt + ": starting Python");
                long t = System.currentTimeMillis();
                Python.start(new AndroidPlatform(app));
                debug("attempt " + attempt + ": Python.start returned after "
                        + (System.currentTimeMillis() - t) + "ms");
            } else {
                debug("attempt " + attempt + ": Python already started");
            }
            Python py = Python.getInstance();
            bridge = py.getModule("nvidiator.bridge");
            String lang = Prefs.s(app, Prefs.LANGUAGE, "");
            if (lang.isEmpty()) lang = Locale.getDefault().toString();
            locale = bridge.callAttr("init", appDir.getAbsolutePath(), lang).toString();
            messages = new JSONObject(bridge.callAttr("messages").toString());
            applyConfig(app);
            ready = true;
            error = null;
            Log.i(TAG, "NVDA core ready, Python " + bridge.callAttr("pythonVersion") + ", locale " + locale);
            debug("attempt " + attempt + ": ready after " + (System.currentTimeMillis() - began) + "ms");
        } catch (Throwable t) {
            error = t.toString();
            Log.e(TAG, "NVDA core failed to start (try " + attempt + " of 3): " + t, t);
            debug("attempt " + attempt + ": failed after " + (System.currentTimeMillis() - began)
                    + "ms with " + t.getClass().getName() + ": " + t.getMessage());
        }
        return ready;
    }

    /** Copies NVDA's locale folder (symbols.dic, characterDescriptions.dic, nvda.mo) to real files. */
    private static File extractLocaleData(Context app) throws Exception {
        File appDir = new File(app.getFilesDir(), "nvda");
        File marker = new File(appDir, ".version");
        String want = BuildConfig.VERSION_NAME + "/" + BuildConfig.VERSION_CODE;
        if (marker.exists()) {
            try (InputStream in = new java.io.FileInputStream(marker)) {
                byte[] b = new byte[64];
                int n = in.read(b);
                if (n > 0 && new String(b, 0, n, "UTF-8").equals(want)) return appDir;
            }
        }
        copyAssetDir(app.getAssets(), "nvda/locale", new File(appDir, "locale"));
        try (OutputStream o = new FileOutputStream(marker)) { o.write(want.getBytes("UTF-8")); }
        return appDir;
    }

    private static void copyAssetDir(AssetManager am, String path, File out) throws Exception {
        String[] list = am.list(path);
        if (list == null || list.length == 0) {
            out.getParentFile().mkdirs();
            try (InputStream in = am.open(path); OutputStream o = new FileOutputStream(out)) {
                byte[] buf = new byte[65536];
                int n;
                while ((n = in.read(buf)) > 0) o.write(buf, 0, n);
            }
            return;
        }
        out.mkdirs();
        for (String name : list) copyAssetDir(am, path + "/" + name, new File(out, name));
    }

    public static synchronized void applyConfig(Context c) {
        if (bridge == null) return;
        try {
            bridge.callAttr("setConfig", "speech", "symbolLevel", Prefs.symbolLevel(c));
            bridge.callAttr("setConfig", "presentation", "reportObjectPositionInformation", Prefs.reportPosition(c));
            bridge.callAttr("setConfig", "presentation", "reportObjectDescriptions", Prefs.reportDescriptions(c));
            bridge.callAttr("setConfig", "keyboard", "speakTypedCharacters", Prefs.typedChars(c));
            bridge.callAttr("setConfig", "keyboard", "speakTypedWords", Prefs.typedWords(c));
        } catch (Throwable t) {
            Log.w(TAG, "applyConfig", t);
        }
    }

    public static synchronized void setLanguage(Context c, String lang) {
        if (!ready) return;
        try {
            if (lang == null || lang.isEmpty()) lang = Locale.getDefault().toString();
            locale = bridge.callAttr("setLanguage", lang).toString();
            messages = new JSONObject(bridge.callAttr("messages").toString());
        } catch (Throwable t) {
            Log.w(TAG, "setLanguage", t);
        }
    }

    // ---- 2.5 watchdog support: what is running, progress beats, skip list ----------------------
    private static final java.util.concurrent.ConcurrentHashMap<Long, Object[]> inflight = new java.util.concurrent.ConcurrentHashMap<>();
    /** The last time Python proved it is alive: a pong, a progress beat, or any finished call. */
    public static volatile long lastBeat = android.os.SystemClock.uptimeMillis();
    private static android.content.SharedPreferences skipPrefs;
    private static final java.util.Set<String> HEAVY = new java.util.HashSet<>(java.util.Arrays.asList(
            "restart", "installBundle", "updateAddon", "removeAddon", "selectSynth", "showAddonSettingsPanel", "healthScan", "addonUpdates",
            "autoUpdateAddons", "init", "reboot", "runToolsMenuItem", "synthSpeak", "filePicked", "listLanguages", "synthList"));
    private static final java.util.Set<String> SKIPPABLE = new java.util.HashSet<>(java.util.Arrays.asList(
            "showAddonSettingsPanel", "selectSynth", "healthScan", "addonUpdates", "autoUpdateAddons",
            "filePicked"));

    /** Called from Python (androidApi.heartbeat) during long jobs: still working, not frozen. */
    public static void beat() { lastBeat = android.os.SystemClock.uptimeMillis(); }

    public static void initSkip(Context c) { skipPrefs = c.getApplicationContext().getSharedPreferences("watchdog", Context.MODE_PRIVATE); }

    /** The oldest call still running: {name, key, ageMs, heavy}, or null when Python is idle. */
    public static Object[] oldestInflight() {
        Object[] best = null;
        for (Object[] v : inflight.values()) if (best == null || (Long) v[1] < (Long) best[1]) best = v;
        if (best == null) return null;
        String fn = (String) best[0];
        return new Object[]{fn, best[2], android.os.SystemClock.uptimeMillis() - (Long) best[1], HEAVY.contains(fn)};
    }

    /** Remember what was running when the app froze, so the next try can skip it. */
    public static void rememberFrozen(String fn, String key) {
        if (skipPrefs == null || fn == null || !SKIPPABLE.contains(fn)) return;
        java.util.Set<String> set = new java.util.HashSet<>(skipPrefs.getStringSet("skip", new java.util.HashSet<>()));
        set.add(fn + ":" + key);
        skipPrefs.edit().putStringSet("skip", set).apply();
    }

    public static boolean heavyNow() { Object[] o = oldestInflight(); return o != null && (Boolean) o[3]; }

    private static String keyOf(Object[] args) { return args == null || args.length == 0 ? "" : String.valueOf(args[0]); }

    private static String call(String fn, Object... args) {
        if (!ready) return null;
        if (frozen && !"ping".equals(fn)) return null;
        if (skipPrefs != null && SKIPPABLE.contains(fn)) {
            // This exact job froze the app last time: skip it once (the user can try again).
            java.util.Set<String> set = new java.util.HashSet<>(skipPrefs.getStringSet("skip", new java.util.HashSet<>()));
            String k = fn + ":" + keyOf(args);
            if (set.remove(k)) {
                skipPrefs.edit().putStringSet("skip", set).apply();
                Log.w(TAG, "skipping " + k + " because it froze the app last time");
                return null;
            }
        }
        boolean track = !"ping".equals(fn);
        long id = Thread.currentThread().getId();
        if (track) inflight.put(id, new Object[]{fn, android.os.SystemClock.uptimeMillis(), keyOf(args)});
        try {
            PyObject r = bridge.callAttr(fn, args);
            lastBeat = android.os.SystemClock.uptimeMillis();
            return r == null ? null : r.toString();
        } catch (Throwable t) {
            Log.w(TAG, fn + " failed", t);
            return null;
        } finally {
            if (track) inflight.remove(id);
        }
    }

    /** Python's thread stacks, written to the log. Runs on its own thread with a time limit. */
    public static String dumpPythonStacks() { return call("dumpStacks"); }

    public static String describeFocus(String node, String entered, String exited, String reason) {
        return call("describeFocus", node, entered, exited, reason);
    }

    public static String describe(String node, String reason) { return call("describe", node, reason); }
    public static String stateSpeech(String node) { return call("stateSpeech", node); }
    public static String roleInfo(String node) { return call("roleInfo", node); }
    public static String filterSpeech(String text) { return call("filterSpeech", text); }
    public static String processSymbols(String text, int level) { return call("processSymbols", text, level); }
    public static String speakCharacter(String ch) { return call("speakCharacter", ch); }

    /** How the typed-character echo says one character: the symbol or the letter, with no "cap"
     *  word. Speech.speakCharacter adds that word itself when "Say cap before capitals" is on, so
     *  asking for it here as well said "cap cap A" and said "cap" with the setting off. */
    public static String spokenCharacter(String ch) { return call("speakCharacter", ch, false); }
    public static String characterDescription(String ch) { return call("characterDescription", ch); }
    public static String roleName(String role) { return call("roleName", role); }
    public static String languages() { return call("listLanguages"); }
    public static String addonSettingsPanels() { return call("addonSettingsPanels"); }
    public static String showAddonSettingsPanel(int id) { return call("showAddonSettingsPanel", id); }
    public static String synthList() { return call("synthList"); }
    public static String selectSynth(String name) {
        String r = call("selectSynth", name == null ? "" : name);
        boolean ok = false;
        try { ok = r != null && new org.json.JSONObject(r).optBoolean("ok"); } catch (Throwable ignored) { }
        Speech.synthActive = ok && name != null && !name.isEmpty();
        return r;
    }
    /** The app's own phrase, spoken by the chosen synthesizer. "" = worked, else the reason. */
    public static String synthSpeak(String text) { return call("synthSpeak", text); }
    public static String synthVoices() { String r = call("synthVoices"); return r == null ? "[]" : r; }
    public static void synthCancel() { call("synthCancel"); }
    public static String toolsMenuItems() { return call("toolsMenuItemsJson"); }
    /** NVDA's Tools menu (or the add-on entries of "preferences" / "help") as nested rows. */
    public static String menuTree(String which) { String r = call("menuTreeJson", which); return r == null ? "[]" : r; }
    /** Tools, View log: this session's NVDA log. */
    public static String logText() { String r = call("logText"); return r == null ? "" : r; }
    public static String addonUpdates(String cacheDir, String lang) { return call("addonUpdates", cacheDir, lang); }
    public static String healthScan(String cacheDir, boolean auto) { return call("healthScan", cacheDir, auto); }
    public static String autoUpdateAddons(String cacheDir, String lang) { return call("autoUpdateAddons", cacheDir, lang); }
    public static String filePicked(String token, String path) { return call("filePicked", token == null ? "" : token, path == null ? "" : path); }
    public static String updateAddon(String id, String channel, String cacheDir) { return call("updateAddon", id, channel, cacheDir); }
    public static String ignoreAddonUpdate(String cacheDir, String name, String version, boolean forever) { return call("ignoreAddonUpdate", cacheDir, name, version, forever); }
    public static String userDictionary(String action, String a, String b, boolean whole) { return call("userDictionary", action, a, b, whole); }
    public static String runToolsMenuItem(int id) { return call("runToolsMenuItem", id); }
    public static String formAction(String token, String action) { return call("formAction", token, action); }

    /** One of NVDA's translated messages (see bridge.messages), or the English fallback. */
    public static String msg(String key, String fallback) {
        String v = messages.optString(key, "");
        return v.isEmpty() ? fallback : v;
    }

    public static PyObject module(String name) {
        return Python.getInstance().getModule(name);
    }
}
