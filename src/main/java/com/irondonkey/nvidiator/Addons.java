// Nvidiator Android: the Java side of NVDA add-ons.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
//
// Add-on code itself runs in Python (addonHandler.py); this class only carries the calls
// across. Scripts run on their own thread, never on the UI thread, so a script that loops
// cannot freeze the reader.
package com.irondonkey.nvidiator;

import android.content.Context;
import android.util.Log;

import com.chaquo.python.PyObject;

import org.json.JSONArray;

import java.io.File;

/**
 * Java side of add-on support. All add-on code runs in Python (addonHandler.py); this class only
 * calls it, and never lets an add-on error reach the screen reader. Calls that run add-on code
 * (start, restart, gestures) must run on the Python thread, not the main thread.
 * Part of Nvidiator Android, an unofficial port of NVDA to Android.
 * Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
 */
final class Addons {
    private static final String TAG = "Nvidiator";
    private static volatile boolean started = false;

    private Addons() {}

    static File dir(Context c) { return new File(c.getApplicationContext().getFilesDir(), "addons"); }

    private static PyObject handler() { return NvdaPy.module("addonHandler"); }

    /** Loads the enabled add-ons. Returns the ones that failed and were turned off (summary, reason). */
    static JSONArray start(Context c) { return start(c, false); }

    /** locked: the phone has not been unlocked since it started; add-ons that fail now are
     *  skipped, not turned off, and load again at the unlock. */
    static JSONArray start(Context c, boolean locked) {
        if (!NvdaPy.ready()) return new JSONArray();
        try {
            String r = handler().callAttr("initialize", dir(c).getAbsolutePath(), locked).toString();
            started = true;
            refreshWanted();
            return new JSONArray(r);
        } catch (Throwable t) {
            Log.e(TAG, "add-ons failed to start", t);
            return new JSONArray();
        }
    }

    static JSONArray restart() {
        if (!started) return new JSONArray();
        try {
            JSONArray r = new JSONArray(handler().callAttr("restart").toString());
            refreshWanted();
            return r;
        } catch (Throwable t) {
            Log.e(TAG, "add-ons failed to restart", t);
            return new JSONArray();
        }
    }

    static void stop() {
        if (!started) return;
        try { handler().callAttr("terminate"); } catch (Throwable t) { Log.w(TAG, "add-on terminate", t); }
        started = false;
        refreshWanted();
    }

    static boolean started() { return started; }

    /** Result of offering a gesture to the add-ons. */
    static final class GestureResult {
        final boolean handled;
        final String failedAddon, reason;
        GestureResult(boolean handled, String failedAddon, String reason) {
            this.handled = handled; this.failedAddon = failedAddon; this.reason = reason;
        }
    }

    /** Add-on scripts run here, never on the main thread.
     *
     *  A script that loops in Python keeps answering the watchdog's ping (a pure Python loop does
     *  not stop other threads running Python), so the watchdog cannot see it. On the main thread
     *  it would hold the whole reader. Here it holds one thread, and the gate below stops a
     *  stuck script from being dispatched again. */
    private static final java.util.concurrent.ExecutorService scripts =
            java.util.concurrent.Executors.newSingleThreadExecutor(r -> {
                Thread t = new Thread(r, "addon-scripts");
                t.setDaemon(true);
                return t;
            });
    private static final ScriptGate gate = new ScriptGate();
    /** How long the caller waits for a script's answer before treating the script as stuck. */
    static final long SCRIPT_WAIT_MS = ScriptGate.FULL_WAIT_MS;

    /** Told when add-on commands pause because a script is stuck, and when they come back, so
     *  the reader can say so: the pause used to be a log line and nothing else. */
    interface Listener {
        void onAddonsPaused();
        void onAddonsResumed();
    }

    private static volatile Listener listener;

    static void setListener(Listener l) { listener = l; }

    /** Runs the add-on script bound to an NVDA gesture identifier such as "ts:2finger_double_tap".
     *
     *  The script itself runs on the script thread. The caller waits a bounded time for the
     *  answer, because "handled" decides whether the reader's own command runs afterwards and
     *  the two must not both fire. Once a script is known to be stuck, later gestures skip the
     *  add-ons entirely instead of queueing behind it, so a looping add-on costs the reader one
     *  short wait and then nothing. */
    static GestureResult gesture(String identifier, String displayName) {
        if (!started) return new GestureResult(false, null, null);
        ScriptGate.Dispatch dispatch = gate.begin(android.os.SystemClock.uptimeMillis());
        if (dispatch != ScriptGate.Dispatch.RUN) return new GestureResult(false, null, null);
        java.util.concurrent.Future<GestureResult> answer = scripts.submit(() -> {
            try { return gestureNow(identifier, displayName); }
            finally {
                if (gate.finished(android.os.SystemClock.uptimeMillis())) {
                    Listener l = listener;
                    if (l != null) l.onAddonsResumed();
                }
            }
        });
        try {
            return answer.get(gate.waitBudget(), java.util.concurrent.TimeUnit.MILLISECONDS);
        } catch (java.util.concurrent.TimeoutException e) {
            if (answer.isDone()) {
                // It finished as the wait expired: take the answer rather than call it stuck.
                try { return answer.get(); } catch (Throwable ignored) { return new GestureResult(false, null, null); }
            }
            if (gate.timedOut()) {
                Listener l = listener;
                if (l != null) l.onAddonsPaused();
            }
            Log.w(TAG, "add-on script for " + identifier + " did not return in time; add-on commands are paused until it does");
            return new GestureResult(false, null, null);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return new GestureResult(false, null, null);
        } catch (java.util.concurrent.ExecutionException e) {
            Log.w(TAG, "add-on gesture", e.getCause());
            return new GestureResult(false, null, null);
        }
    }

    /** The script itself. Runs on the script thread, never on the main thread. */
    private static GestureResult gestureNow(String identifier, String displayName) {
        try {
            org.json.JSONObject o = new org.json.JSONObject(handler().callAttr("runGesture", identifier, displayName).toString());
            return new GestureResult(o.optBoolean("handled"), o.has("failed") ? o.optString("failed") : null, o.optString("reason", ""));
        } catch (Throwable t) {
            Log.w(TAG, "add-on gesture", t);
            return new GestureResult(false, null, null);
        }
    }

    static String summaryOf(String name) {
        try {
            JSONArray a = list();
            for (int i = 0; i < a.length(); i++) {
                if (name.equals(a.getJSONObject(i).optString("name"))) return a.getJSONObject(i).optString("summary", name);
            }
        } catch (Exception ignored) {}
        return name;
    }

    static JSONArray list() {
        try { return new JSONArray(handler().callAttr("listAddons").toString()); }
        catch (Throwable t) { return new JSONArray(); }
    }

    static JSONArray gestureBindings() {
        if (!started) return new JSONArray();
        try { return new JSONArray(handler().callAttr("gestureBindings").toString()); }
        catch (Throwable t) { return new JSONArray(); }
    }

    /** Installed add-ons with their status and runnable scripts, for the Add-ons screen. */
    static JSONArray scriptList() {
        try { return new JSONArray(handler().callAttr("scriptList").toString()); }
        catch (Throwable t) { Log.w(TAG, "scriptList", t); return new JSONArray(); }
    }

    /** Runs one add-on script from the Add-ons screen. Never throws; JSON {ok} or {ok, failed, reason}. */
    static org.json.JSONObject runScript(String addon, String script) {
        try { return new org.json.JSONObject(handler().callAttr("runScript", addon, script).toString()); }
        catch (Throwable t) {
            Log.w(TAG, "runScript", t);
            try { return new org.json.JSONObject("{\"ok\":false,\"reason\":\"The command could not be run.\"}"); }
            catch (Exception impossible) { return new org.json.JSONObject(); }
        }
    }

    /** Gives an add-on script a touch gesture, so the gesture runs it. Returns JSON {gesture} or {error}. */
    static org.json.JSONObject assignScript(String addon, String script, String tsIdentifier) {
        try { return new org.json.JSONObject(handler().callAttr("assignScriptGesture", addon, script, tsIdentifier).toString()); }
        catch (Throwable t) {
            Log.w(TAG, "assignScript", t);
            try { return new org.json.JSONObject("{\"error\":\"The gesture could not be saved.\"}"); }
            catch (Exception impossible) { return new org.json.JSONObject(); }
        }
    }

    /** Removes the touch gesture assigned to one add-on script. */
    static void unassignScript(String addon, String script) {
        try { handler().callAttr("unassignScriptGesture", addon, script); }
        catch (Throwable t) { Log.w(TAG, "unassignScript", t); }
    }

    /** Reads a package's manifest. Throws with NVDA's reason when it is not a valid add-on. */
    static org.json.JSONObject bundleInfo(String path) throws Exception {
        return new org.json.JSONObject(handler().callAttr("bundleInfo", path).toString());
    }

    static String install(String path) throws Exception {
        return handler().callAttr("installBundle", path).toString();
    }

    /** Installs a bundled default add-on unless it was already installed (or the user removed
     * it). Returns "installed", "present", "marker" or "none". */
    static String installDefault(String path) {
        if (path == null || path.isEmpty() || !started) return "none";
        try { return handler().callAttr("installDefaultIfMissing", path).toString(); }
        catch (Throwable t) { Log.w(TAG, "installDefault", t); return "none"; }
    }

    /** Installs a bundled add-on on the first run and leaves it turned off, so it is offered
     * rather than imposed. Returns "installed", "present", "marker" or "none", the same as
     * {@link #installDefault}. The marker is what keeps it to one time: a person who turns the
     * add-on on afterwards is never overruled by the next start. */
    static String installDefaultDisabled(String path) {
        if (path == null || path.isEmpty() || !started) return "none";
        try { return handler().callAttr("installDefaultDisabledIfMissing", path).toString(); }
        catch (Throwable t) { Log.w(TAG, "installDefaultDisabled", t); return "none"; }
    }

    /** Removes add-ons of features that no longer exist (the Windows games runner) and the
     *  files they left behind. True when something was removed. */
    static boolean removeRetired() {
        boolean any = false;
        try {
            NvidiatorService svc = NvidiatorService.get();
            if (svc != null) {
                for (String d : new String[]{"wine_runtime", "wine_prefix", "wine_apps", "runnerGames"}) {
                    java.io.File f = new java.io.File(svc.getFilesDir(), d);
                    if (f.exists()) deleteTree(f);
                }
            }
        } catch (Throwable t) { Log.w(TAG, "removeRetired files", t); }
        try {
            String r = handler().callAttr("removeRetired").toString();
            any = "removed".equals(r);
        } catch (Throwable t) { Log.w(TAG, "removeRetired", t); }
        return any;
    }

    private static void deleteTree(java.io.File f) {
        java.io.File[] kids = f.isDirectory() && !isLink(f) ? f.listFiles() : null;
        if (kids != null) for (java.io.File k : kids) deleteTree(k);
        //noinspection ResultOfMethodCallIgnored
        f.delete();
    }

    private static boolean isLink(java.io.File f) {
        try { return java.nio.file.Files.isSymbolicLink(f.toPath()); } catch (Throwable t) { return false; }
    }

    static void setEnabled(String name, boolean enabled) {
        try { handler().callAttr("setEnabled", name, enabled); } catch (Throwable t) { Log.w(TAG, "setEnabled", t); }
    }

    /** Removes an add-on for real. Returns "" when it worked, or the reason in simple words. */
    static String remove(String name, boolean deleteSettings) {
        try {
            String json = handler().callAttr("remove", name, deleteSettings).toString();
            org.json.JSONObject r = new org.json.JSONObject(json);
            if (r.optBoolean("ok")) return "";
            String e = r.optString("error");
            return e.isEmpty() ? "The add-on could not be removed." : e;
        } catch (Throwable t) {
            Log.w(TAG, "remove", t);
            // The reader's Python side failed: delete the folder directly, so it is not stuck.
            try {
                return NvidiatorService.removeAddonOnDisk(NvidiatorService.get(), name) ? "" : "The add-on could not be removed: " + t.getMessage();
            } catch (Throwable t2) {
                return "The add-on could not be removed: " + t.getMessage();
            }
        }
    }

    static void remove(String name) { remove(name, false); }

    static boolean restartPending() {
        try { return handler().callAttr("isRestartPending").toBoolean(); } catch (Throwable t) { return false; }
    }

    /** NVDA's touch gesture identifier for one of Nvidiator's gestures, e.g. 2fingerDoubleTap -> ts:2finger_double_tap. */
    static String tsIdentifier(String key) {
        String fingers = "";
        String rest = key;
        if (key.length() > 7 && Character.isDigit(key.charAt(0)) && key.startsWith("finger", 1)) {
            fingers = key.charAt(0) + "finger_";
            rest = key.substring(7);
        }
        String r;
        switch (rest) {
            case "Tap": r = "tap"; break;
            case "DoubleTap": r = "double_tap"; break;
            case "TripleTap": r = "triple_tap"; break;
            case "DoubleTapHold": r = "double_tapAndHold"; break;
            default:
                // swipeRight -> flickRight, swipeLeftRight -> flickLeft_flickRight; 3fingerSwipeUp -> 3finger_flickUp
                String s = rest.startsWith("swipe") ? rest.substring(5) : rest.startsWith("Swipe") ? rest.substring(5) : rest;
                StringBuilder b = new StringBuilder();
                int i = 0;
                while (i < s.length()) {
                    int j = i + 1;
                    while (j < s.length() && Character.isLowerCase(s.charAt(j))) j++;
                    if (b.length() > 0) b.append('_');
                    b.append("flick").append(s, i, j);
                    i = j;
                }
                r = b.toString();
        }
        return "ts:" + fingers + r;
    }

    // ---- v0.2: events and speech hooks ----------------------------------------------------------

    private static volatile java.util.Set<String> wantedEvents = java.util.Collections.emptySet();
    private static volatile boolean speechHooks = false;

    /** Reads which events the running add-ons handle. Call on the Python thread after any change. */
    static void refreshWanted() {
        if (!started) { wantedEvents = java.util.Collections.emptySet(); speechHooks = false; return; }
        try {
            org.json.JSONObject o = new org.json.JSONObject(handler().callAttr("wantedInfo").toString());
            java.util.Set<String> w = new java.util.HashSet<>();
            JSONArray a = o.optJSONArray("events");
            if (a != null) for (int i = 0; i < a.length(); i++) w.add(a.optString(i));
            wantedEvents = w;
            speechHooks = o.optBoolean("speech");
        } catch (Throwable t) {
            Log.w(TAG, "add-on wanted events", t);
        }
    }

    static boolean wants(String event) { return started && wantedEvents.contains(event); }

    static boolean speechHooks() { return started && speechHooks; }

    /** Sends an event to the add-ons. Run on the Python thread. Returns add-ons that failed and were turned off. */
    static JSONArray event(String name, String nodeJson, String extraJson) {
        if (!started) return new JSONArray();
        try {
            JSONArray r = new JSONArray(handler().callAttr("dispatchEvent", name, nodeJson, extraJson == null ? "" : extraJson).toString());
            if (r.length() > 0) refreshWanted();
            return r;
        } catch (Throwable t) {
            Log.w(TAG, "add-on event " + name, t);
            return new JSONArray();
        }
    }

    /** Speaks text through the add-ons' speech hooks. Run on the Python thread. */
    static void speakThrough(String text, boolean interrupt) {
        handler().callAttr("speakThrough", text, interrupt);
    }
}
