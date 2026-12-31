// Nvidiator Android: the screen reader itself.
// An unofficial, experimental port of NVDA's sound and feel to Android, built on NVDA's source
// (https://github.com/nvaccess/nvda). Not affiliated with or endorsed by NV Access.
// Licensed under the GNU GPL version 2.
//
// On Windows NVDA's core watches IAccessible/UIA events. Here an AccessibilityService does that
// job and hands each object to NVDA's Python code (controlTypes, characterProcessing and the
// ported getPropertiesSpeech) to decide what to say. NVDA's sounds and beeps are played as NVDA
// plays them, and NVDA's touch gestures and keyboard commands are mapped onto Android.
package com.irondonkey.nvidiator;

import android.accessibilityservice.AccessibilityGestureEvent;
import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.AccessibilityServiceInfo;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.BroadcastReceiver;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.app.KeyguardManager;
import android.media.AudioDeviceCallback;
import android.media.AudioDeviceInfo;
import android.media.AudioManager;
import android.os.BatteryManager;
import android.os.Build;
import android.os.UserManager;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.provider.Settings;
import android.text.TextUtils;
import android.util.Log;
import android.view.KeyEvent;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityManager;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;

import org.json.JSONArray;
import org.json.JSONObject;

import java.text.DateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class NvidiatorService extends AccessibilityService {
    private static final String TAG = "Nvidiator";
    private static volatile NvidiatorService instance;

    public static NvidiatorService get() { return instance; }

    final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService pyThread = Executors.newSingleThreadExecutor();
    private final ExecutorService formExecutor = Executors.newCachedThreadPool();
    Speech speech;

    // Navigator object (NVDA's review position) and focus.
    private AccessibilityNodeInfo navigator;
    private AccessibilityNodeInfo focus;
    private List<AccessibilityNodeInfo> lastContainers = new ArrayList<>();
    private boolean textMode = false;           // NVDA's touch modes: object or text
    // The edge the person has already been told about, and which way they were going: the boundary
    // line is tied to the gesture, so the first swipe past the end says the line and stays, and the
    // second wraps. Any move that lands somewhere resets it, so a person who leaves the edge and
    // comes back is told again.
    private int edgeSaidDir;
    private boolean passThrough = false;        // NVDA's focus mode for quick navigation keys
    private boolean inEditField = false;
    private boolean inputHelp = false;

    // Review cursor for text mode on non-editable objects.
    private String reviewText = "";
    private int reviewPos = 0;

    // Text echo state.
    private long lastTextChange = 0;
    private int lastSelStart = -1, lastSelEnd = -1;
    private AccessibilityNodeInfo lastSelNode;

    // Touch.
    private AccessibilityNodeInfo lastHover;
    private boolean lastHoverIme = false;
    private long lastHoverAt = 0L;
    private AccessibilityNodeInfo prevImeHover;
    private long prevImeHoverAt = 0L;
    private boolean touchExploring = false;
    // v0.2: speech interrupt on double tap / double tap and hold (the WhatsApp bug)
    private final TapTracker tapTracker = new TapTracker();
    private AccessibilityNodeInfo touchFirstNode;   // the first item explored during this touch
    private AccessibilityNodeInfo holdGuardNode;    // don't re-read this item while the finger is held
    private long holdGuardUntil = 0;
    private final Runnable holdCheck = () -> {
        if (tapTracker.checkHold(SystemClock.uptimeMillis()) == TapTracker.Result.HOLD) interruptForTap();
    };
    // v0.2: customizable gestures
    private Map<String, String> gestureOverrides;
    /** The user's keyboard changes, in the same shape as the gesture ones. */
    private Map<String, String> keyOverrides;
    // v0.2: screen lock announcements and the PIN fix
    private BroadcastReceiver screenReceiver;
    private long lastPasswordEvent = 0;
    private long pinStarSpokenAt = 0;
    private String starText;   // NVDA's word for "*", cached so PIN typing never waits on Python
    private AudioDeviceCallback audioDevices;
    private boolean audioDevicesPrimed = false;
    private boolean gestureInProgress = false;

    // Say all.
    private List<AccessibilityNodeInfo> sayAllList;
    private boolean sayAllActive = false;
    /** Bumped by every new reading and by every stop, so a description that is still running on
     *  the Python thread knows its reading is over and says nothing. */
    private volatile int sayAllGen = 0;
    /** How many items this reading has spoken, so a page that keeps loading more still ends. */
    private int sayAllRead = 0;
    /** True when this reading stopped at the limit rather than at the end of the page. */
    private boolean sayAllCapped = false;
    /** How many stops are described before the first word is spoken. */
    private static final int SAY_ALL_HEAD_STOPS = 3;

    // Misc.
    private int lastProgress = -1;
    /** When the speech safety net last started counting. It counts unlocked time only; see
     *  SpeechNet and speechNetCheck(). */
    private long speechNetFrom = 0;
    private String lastLive = "";
    private long lastLiveTime = 0;
    private String lastStateSpoken = "";
    private long lastQuitPress = 0;
    private long lastTimePress = 0;
    private int settingsRingIndex = 0;
    private boolean nvdaKeyDown = false;
    private boolean nvdaKeyUsed = false;
    private AccessibilityNodeInfo ownFocusTarget;
    // Snapshot for the Python console (NVDA's focus, nav, fg snapshot variables).
    private AccessibilityNodeInfo snapFocus, snapNav, snapFg;

    private final Runnable windowChanged = this::onWindowSettled;

    // ------------------------------------------------------------------ lifecycle

    @Override
    protected void onServiceConnected() {
        // Debug only: this is the point where the Python core is started, so a start-path problem
        // needs to show whether the service ever got here at all.
        if (BuildConfig.DEBUG) Log.i("Nvidiator", "core: accessibility service connected");
        CrashLog.note("accessibility service connected");
        // From here until the app turns the reader off itself, the reader is meant to be on: if the
        // platform takes the service away, the watch in the application object says so.
        ReaderWatch.wantOn(this);
        instance = this;
        Sounds.init(this);
        SpeechHistory.init(this);
        // Add-on commands can pause when a script will not return, and they come back on their
        // own when it does. Both used to be a log line; the user hears them now.
        Addons.setListener(new Addons.Listener() {
            @Override public void onAddonsPaused() {
                main.post(() -> speakDirect(getString(R.string.addons_paused), true));
            }
            @Override public void onAddonsResumed() {
                main.post(() -> speakDirect(getString(R.string.addons_resumed), true));
            }
        });
        // Sleep mode is a preference now, not a memory: load it before anything can speak.
        loadSleepingApps();
        syncFormatting();
        AccessibilityServiceInfo info = getServiceInfo();
        if (info != null && Build.VERSION.SDK_INT >= 34) {
            try {
                info.setMotionEventSources(android.view.InputDevice.SOURCE_TOUCHSCREEN);
                setServiceInfo(info);
            } catch (Throwable t) { Log.w(TAG, "motion event sources", t); }
        }
        if (info != null && Build.VERSION.SDK_INT >= 30) {
            info.flags |= AccessibilityServiceInfo.FLAG_REQUEST_MULTI_FINGER_GESTURES
                    | AccessibilityServiceInfo.FLAG_REQUEST_2_FINGER_PASSTHROUGH;
            setServiceInfo(info);
        }
        if (info != null && (info.flags & AccessibilityServiceInfo.FLAG_REQUEST_FILTER_KEY_EVENTS) == 0) {
            info.flags |= AccessibilityServiceInfo.FLAG_REQUEST_FILTER_KEY_EVENTS;
            setServiceInfo(info);
        }
        speech = new Speech(this);
        speech.setCallback(new Speech.UtteranceCallback() {
            @Override public void onStart(String id) { onUtteranceStart(id); }
            @Override public void onDone(String id) { onUtteranceDone(id); }
        });
        // A phone speech engine that dies mid-session used to leave the reader mute and silent
        // about it. Speech restarts it once; this is what the user hears when that fails.
        speech.setFailureHandler(this::onSpeechEngineLost);
        Sounds.play("start");
        speech.start(this::onSpeechReady);
        registerV02Receivers();
        watchOtherReaders();
        // Right after a restart, before the first unlock, /data is still encrypted: Python
        // and the TTS engine cannot start yet. Navigation and sounds work from the start;
        // focus moves confirm with a beep until speech is possible, and the full reader
        // comes back on its own at the unlock.
        try {
            if (!((UserManager) getSystemService(USER_SERVICE)).isUserUnlocked()) {
                coreMode = true;
                Log.i(TAG, "device locked at start: core mode");
            }
        } catch (Throwable ignored) { }
        main.postDelayed(() -> nvdaFolderTick(), 3500);
        main.postDelayed(this::coreModeCheck, 12000);
        registerCoreReceiver();
        // NVDA's Python modules start in the background; plain speech works until they are ready.
        pyThread.execute(() -> {
            boolean ok = NvdaPy.ensure(this);
            main.post(() -> {
                if (ok) {
                    // Python runs from device-protected storage, so the full reader is up even
                    // before the first unlock: a core that answered at last leaves core mode,
                    // whether or not the phone was locked when the twelve-second check ran.
                    if (CoreMode.leave(coreMode, true, NvdaPy.frozen())) {
                        coreMode = false;
                        Log.i(TAG, "the core answered late: leaving core mode");
                    }
                    try {
                        NvdaPy.module("nvidiator.androidApi").callAttr("setService", this);
                    } catch (Throwable t) { Log.w(TAG, "setService", t); }
                    // v0.2: NVDA's welcome dialog, on first run (and later only if its checkbox is ticked).
                    if (!lockedNow() && (!Prefs.b(this, Prefs.WELCOME_DONE, false) || Prefs.showWelcome(this))) {
                        main.postDelayed(() -> {
                            try { openActivity(WelcomeActivity.class); } catch (Throwable t) { Log.w(TAG, "welcome", t); }
                        }, 1500);
                    }
                    // v0.2: load add-ons. A failing add-on is turned off and reported, never fatal.
                    // Two bundles ship in the APK. Navigation Sound Effects installs itself on the
                    // first run, enabled, because it is what makes the reader sound like NVDA. The
                    // YouTube ad skipper also installs on the first run, but stays off until the
                    // person turns it on: it clicks a button inside another app, so it is offered,
                    // not imposed.
                    pyThread.execute(() -> {
                        JSONArray failed = Addons.start(this, lockedNow());
                if (Addons.speechHooks()) { try { NvdaPy.filterSpeech("NVDA"); } catch (Throwable ignored) {} }
                        // The fleet finished loading: the watchdog may arm itself now. Its
                        // first job is one healthy probe, so start-up can never trip it.
                        startWatchdog();
                        String extra = Addons.installDefault(navSoundsAsset());
                        String skipper = Addons.installDefaultDisabled(youTubeSkipAsset());
                        // Retired features: the Windows games runner add-on is removed from
                        // phones that still have it from an older version.
                        boolean retired = Addons.removeRetired();
                        if ("installed".equals(extra) || "installed".equals(skipper) || retired) {
                            JSONArray more = Addons.restart();
                            if (more != null && more.length() > 0) {
                                failed = mergeFailed(failed, more);
                            }
                        }
                        // Self-check: add-on updates install themselves (unless the user
                        // turned that off), then quietly fix what can be fixed (a new
                        // version of Nvidiator may repair add-ons that failed before).
                        // Speech only happens when something actually changed.
                        new Thread(() -> {
                            int installedCount = 0;
                            if (Prefs.autoUpdateAddons(this) && !lockedNow()) {
                                String upd = NvdaPy.autoUpdateAddons(getApplicationContext().getCacheDir().getAbsolutePath(), NvdaPy.locale());
                                try {
                                    JSONObject ju = new JSONObject(upd == null ? "{}" : upd);
                                    JSONArray done = ju.optJSONArray("updated");
                                    installedCount = done == null ? 0 : done.length();
                                } catch (Throwable ignored) {
                                }
                                if (installedCount > 0) {
                                    final String um = getString(R.string.auto_updates_done, installedCount);
                                    main.post(() -> Ui.speak(um));
                                }
                            }
                            String rep = NvdaPy.healthScan(getApplicationContext().getCacheDir().getAbsolutePath(), true);
                            int fixed = 0, left = 0;
                            try {
                                JSONObject j = new JSONObject(rep == null ? "{}" : rep);
                                fixed = j.optInt("fixedCount", 0);
                                left = j.optInt("unfixed", 0);
                            } catch (Throwable ignored) {
                            }
                            if (fixed > 0) {
                                final String msg = getString(R.string.health_auto, fixed)
                                        + (left > 0 ? " " + getString(R.string.health_left, left) : "");
                                main.post(() -> Ui.speak(msg));
                            }
                        }).start();
                        final JSONArray all = failed;
                        maybeCheckForUpdates();
                        main.post(() -> {
                            reportAddonFailures(all);
                            postMenuNotification();
                            // The synthesizer chosen in Preferences > Speech, if it is an add-on.
                            // Off the main thread: choosing it can take a moment to check that it
                            // really makes sound. One that cannot is dropped from the settings.
                            String synth = Prefs.get(this).getString(Prefs.SYNTH, "");
                            if (!synth.isEmpty()) {
                                new Thread(() -> {
                                    String r = NvdaPy.selectSynth(synth);
                                    boolean synthOk = false;
                                    try {
                                        synthOk = new JSONObject(r == null ? "{}" : r).optBoolean("ok");
                                    } catch (Throwable ignored) {
                                    }
                                    if (!synthOk) Prefs.get(this).edit().remove(Prefs.SYNTH).apply();
                                }).start();
                            }
                        });
                    });
                } else {
                    Sounds.play("error");
                    String why = NvdaPy.error();
                    Log.e(TAG, "NVDA core did not start: " + why);
                    CrashLog.note("NVDA core did not start: " + why);
                    speak(getString(R.string.core_start_failed_fmt,
                            why == null ? getString(R.string.core_start_unknown) : why), false);
                }
            });
        });
        // Safety net: if the reader has no voice at all, turn ourselves off so touch works normally
        // again. Not before the first unlock: the phone's engine cannot start while the user data is
        // still encrypted, so a silent reader at the boot screen is one waiting for the unlock,
        // and turning it off there would leave the user with no reader at all.
        //
        // It asks again rather than asking once. A single look fifteen seconds after connecting
        // took the reader away from a phone whose engine was merely slow or cold, which is the one
        // thing a net like this must not do: see SpeechNet for what ends it now.
        speechNetFrom = SystemClock.uptimeMillis();
        main.postDelayed(this::speechNetCheck, SpeechNet.FIRST_MS);
    }

    /**
     * The safety net, asked again every couple of seconds. SpeechNet holds the judgement; this
     * holds the clock, the log line and the act of turning the reader off.
     */
    private void speechNetCheck() {
        if (speech == null) return;
        // The bundled voice counts as a voice when it is working: a reader speaking through it in
        // core mode is not a reader with no speech, and turning it off was the third case in the
        // audit of 28 December.
        boolean bundled = isInCoreMode() && !espeakDead;
        SpeechNet.Step step = SpeechNet.decide(speech.ready(), speech.starting(), speech.failed(),
                lockedNow(), bundled, SystemClock.uptimeMillis() - speechNetFrom);
        if (step == SpeechNet.Step.WAIT) {
            // A voice, or one still coming. Keep asking while there is still no voice, so an
            // engine that answers late is not read as one that never will.
            if (!speech.ready() && !bundled) main.postDelayed(this::speechNetCheck, SpeechNet.STEP_MS);
            return;
        }
        if (step == SpeechNet.Step.WAIT_LOCKED) {
            // Locked time does not count: the engine cannot start there. Restarting the clock also
            // gives the engine a full countdown from the unlock, which is when it can first answer.
            speechNetFrom = SystemClock.uptimeMillis();
            main.postDelayed(this::speechNetCheck, SpeechNet.STEP_MS);
            return;
        }
        if (step == SpeechNet.Step.OFF_NO_ENGINE) {
            Log.e(TAG, "The speech engine cannot start, turning off so the phone stays usable");
        } else {
            Log.e(TAG, "No speech after " + ((SystemClock.uptimeMillis() - speechNetFrom) / 1000)
                    + " s, turning off so the phone stays usable");
        }
        Sounds.play("error");
        // The app decided this one, so the person is not told the reader was taken away: they are
        // told why it is going, by the sound, and the net is the thing that switched it off.
        ReaderWatch.wantOff(this);
        main.postDelayed(this::disableSelfSafely, 1500);
    }

    /**
     * The update check, where the app is actually alive. Until now it ran only from the main
     * screen, so a person who never opened the app never heard about a build. The service runs
     * whether or not a screen is open, so the check belongs here, and what it leaves behind is a
     * notification rather than a button nobody sees.
     *
     * The rules are the same as they were: LaunchGate keeps it to one real check every six hours
     * and retries in twenty minutes when a check could not run, the channel comes from the
     * installed version, and a version the person skipped is not offered again. The screen keeps
     * its own button for someone who is in the app, and a manual check still runs whenever asked.
     */
    private void maybeCheckForUpdates() {
        long last = 0, lastTry = 0;
        try {
            last = Long.parseLong(Prefs.s(this, Updater.LAST_CHECK, "0"));
            lastTry = Long.parseLong(Prefs.s(this, Updater.LAST_TRY, "0"));
        } catch (Exception ignored) { }
        if (!LaunchGate.shouldCheck(System.currentTimeMillis(), last, lastTry)) return;
        pyThread.execute(() -> {
            org.json.JSONObject o = Updater.check(this);
            String state = o.optString("state", UpdateAnswer.UNREADABLE);
            Log.i("NvidiatorLaunch", "SERVICE-CHECK: asked, state=" + state);
            Prefs.put(this, Updater.LAST_TRY, String.valueOf(System.currentTimeMillis()));
            if (LaunchGate.stampsRun(state)) {
                Prefs.put(this, Updater.LAST_CHECK, String.valueOf(System.currentTimeMillis()));
            }
            if (!o.optBoolean("available", false)) {
                UpdateNotice.clear(this);
                return;
            }
            String version = o.optString("version", "");
            if (version.isEmpty() || Updater.dismissed(this, version)) return;
            UpdateNotice.post(this, version, Updater.channelName(this, Updater.channel()));
        });
    }

    private void onSpeechReady() {
        // Said once, in the log, so a device check can tell "speech is ready" from "the service
        // connected". They are not the same thing: a service that binds and then has no voice takes
        // itself off, and the net that decides that waits a minute for an engine that has not
        // answered rather than fifteen seconds. See SpeechNet.
        if (speech != null && speech.ready()) {
            Log.i(TAG, "SPEECH-READY: engine started, speech is possible");
        }
        if (speech.failed()) {
            if (!Prefs.s(this, Prefs.ENGINE, "").isEmpty() && !speech.usingFallback()) {
                // The chosen engine never started. Fall back to the phone's engine for this
                // session, keep the user's choice, and say so once: the preference used to be
                // cleared here, which threw their voice away for good and told them nothing.
                speech.fallBackFromChosen();
                main.postDelayed(() -> { if (speech.ready()) onSpeechReady(); }, 3000);
            }
            return;
        }
        speech.setDucking(Prefs.b(this, "audioDucking", true));
        main.postDelayed(this::applyTouchExploration, 2500);
        Sounds.setVolume(Prefs.i(this, "soundVolume", 100));
        Nodes.speakPosition = Prefs.b(this, "listPosition", true);
        applyPointerSpeed(Prefs.i(this, "mouseSpeed", 11));
        int starts = Prefs.i(this, "starts", 0);
        Prefs.get(this).edit().putInt("starts", starts + 1).apply();
        StringBuilder sb = new StringBuilder();
        // Like NVDA, greet the user when the reader starts.
        sb.append(m("welcome", getString(R.string.welcome_spoken))).append(" ");
        if (starts < 3) {
            sb.append(getString(R.string.start_hint)).append(" ");
        }
        if (isTalkBackOn()) sb.append(getString(R.string.talkback_also_on)).append(" ");
        if (sb.length() > 0) speech.speak(sb.toString(), false, null, false);
        main.postDelayed(this::onWindowSettled, 400);
    }

    @Override
    public void onInterrupt() {
        try { pyThread.execute(NvdaPy::saveConfig); } catch (Throwable ignored) { }
        if (speech != null) speech.cancel();
        stopSayAll();
    }

    @Override
    public boolean onUnbind(Intent intent) {
        if (BuildConfig.DEBUG) Log.i("Nvidiator", "core: accessibility service unbound");
        shutdown();
        return super.onUnbind(intent);
    }

    @Override
    public void onDestroy() {
        if (BuildConfig.DEBUG) Log.i("Nvidiator", "core: accessibility service destroyed");
        // Turning NVDA off in accessibility settings lands here: say goodbye with NVDA's
        // own exit sound, the same way the start sound marks turning it on.
        if (!exiting) { try { Sounds.play("exit"); } catch (Throwable ignored) {} }
        dismissOverlayMenu();
        shutdown();
        super.onDestroy();
    }

    private volatile boolean shutdownDone = false;

    private void shutdown() {
        if (shutdownDone) return;  // onUnbind and onDestroy both land here
        shutdownDone = true;
        unregisterV02Receivers();
        main.removeCallbacks(releaseGesturesLater);
        followFingers(false);
        if (Build.VERSION.SDK_INT >= 33 && readersListener != null) {
            ((AccessibilityManager) getSystemService(Context.ACCESSIBILITY_SERVICE)).removeAccessibilityServicesStateChangeListener(readersListener);
        }
        if (coreReceiverRegistered) { try { unregisterReceiver(coreReceiver); } catch (Throwable ignored) {} coreReceiverRegistered = false; }
        main.removeCallbacks(holdCheck);
        boolean wasInstance = instance == this;
        if (wasInstance) instance = null;
        // The Python work goes to the Python thread, and the main thread waits for it only when
        // Python is idle: doing it inline here is how onDestroy ends up never returning when
        // Python is wedged, which leaves touch exploration on with no speech.
        ShutdownPolicy.Action action = ShutdownPolicy.decide(NvdaPy.frozen(), NvdaPy.oldestInflight() != null);
        if (action != ShutdownPolicy.Action.SKIP) {
            final java.util.concurrent.CountDownLatch done = new java.util.concurrent.CountDownLatch(1);
            try {
                pyThread.execute(() -> {
                    try { NvdaPy.saveConfig(); } catch (Throwable ignored) {}
                    try { Addons.stop(); } catch (Throwable ignored) {}
                    try {
                        if (wasInstance) NvdaPy.module("nvidiator.androidApi").callAttr("setService", (Object) null);
                    } catch (Throwable ignored) {}
                    finally { done.countDown(); }
                });
                if (action == ShutdownPolicy.Action.WAIT) {
                    done.await(ShutdownPolicy.WAIT_MS, java.util.concurrent.TimeUnit.MILLISECONDS);
                }
            } catch (Throwable ignored) {
                // The executor is gone, or the wait was interrupted: either way, leave now.
            }
        }
        coreSpeech.execute(this::releaseBootEngine);
        if (speech != null) {
            speech.shutdown();
            speech = null;
        }
    }

    private void disableSelfSafely() {
        try {
            if (Build.VERSION.SDK_INT >= 24) disableSelf();
        } catch (Throwable t) {
            Log.e(TAG, "disableSelf", t);
        }
    }

    // ------------------------------------------------------------------ speech helpers

    public void speak(String text) { speak(text, true); }

    public void speak(String text, boolean interrupt) {
        if (sleeping()) return;
        // Core mode (watchdog recovery or pre-unlock): eSpeak speaks first, the phone's
        // synthesizer second - the bundled voice does not depend on the wedged core, and
        // no add-on hook may queue behind it either.
        // Before the first unlock the phone's engine cannot start, so the bundled voice speaks
        // even when the Python core is up and core mode has been left.
        if (coreMode || NvdaPy.frozen() || (lockedNow() && phoneVoiceUnavailable())) {
            if (interrupt && speech != null) speech.cancel();
            if (text == null || text.trim().isEmpty()) return;
            // eSpeak first, on its own thread so a stuck core can never hold the screen;
            // the phone's voice only speaks when eSpeak cannot.
            coreSpeech.execute(() -> {
                if (!espeakSpeak(text)) main.post(() -> speakDirect(text, interrupt));
            });
            return;
        }
        // v0.2: when an add-on registered a speech filter or pre-speech handler, speech goes through
        // NVDA's speech extension points in Python. Otherwise nothing changes and nothing waits.
        if (Addons.speechHooks() && text != null && !text.trim().isEmpty()) {
            if (interrupt && speech != null) speech.cancel();
            pyThread.execute(() -> {
                try { Addons.speakThrough(text, interrupt); }
                catch (Throwable t) { Log.w(TAG, "speech hooks", t); main.post(() -> speakDirect(text, interrupt)); }
            });
            return;
        }
        speakDirect(text, interrupt);
    }

    private final java.util.concurrent.ExecutorService coreSpeech =
            java.util.concurrent.Executors.newSingleThreadExecutor();

    /** Speaks without add-on speech hooks: for speech that already went through them. */
    void speakDirect(String text, boolean interrupt) {
        if (speech != null) speech.speak(text, interrupt);
    }

    /** True while the phone's own engine has no voice yet. Before the first unlock it cannot
     *  start at all, so the reader speaks with the bundled voice until the unlock restarts it. */
    private boolean phoneVoiceUnavailable() {
        return speech == null || !speech.ready();
    }

    /** One real tap at the centre of a node, as the user's own finger would land. The
     *  lift-to-type fallback uses it for keys that ignore a click action - the delete key
     *  among them - so every key types on lift. */
    private void tapKey(AccessibilityNodeInfo k) {
        try {
            android.graphics.Rect r = new android.graphics.Rect();
            k.getBoundsInScreen(r);
            if (r.isEmpty()) return;
            android.graphics.Path p = new android.graphics.Path();
            p.moveTo(r.exactCenterX(), r.exactCenterY());
            android.accessibilityservice.GestureDescription.Builder gb =
                    new android.accessibilityservice.GestureDescription.Builder();
            gb.addStroke(new android.accessibilityservice.GestureDescription.StrokeDescription(p, 0, 40));
            dispatchGesture(gb.build(), null, null);
        } catch (Throwable t) {
            Log.w(TAG, "tapKey", t);
        }
    }

    // ---- v0.2: events for add-ons (event_gainFocus and friends), sent only when an add-on handles them

    private AccessibilityNodeInfo lastAddonFocus;
    private String lastForegroundPkg = "";

    private void addonEvent(String name, AccessibilityNodeInfo n) {
        if (!Addons.wants(name)) return;
        if (NvdaPy.frozen() || coreMode) return; // a wedged core gets no new work
        final String js;
        try { js = n == null ? "" : Nodes.toJson(n).toString(); }
        catch (Throwable t) { return; }
        pyThread.execute(() -> {
            JSONArray failed = Addons.event(name, js, null);
            if (failed.length() > 0) main.post(() -> reportAddonFailures(failed));
        });
    }

    private void addonFocusEvents(AccessibilityNodeInfo n) {
        if (!Addons.started() || n == null) return;
        if (lastAddonFocus != null && !lastAddonFocus.equals(n)) addonEvent("loseFocus", lastAddonFocus);
        addonEvent("gainFocus", n);
        addonEvent("becomeNavigatorObject", n);
        lastAddonFocus = n;
    }

    private void addonEventsFor(AccessibilityEvent e) {
        if (NvdaPy.frozen() || coreMode) return; // a wedged core gets no new work
        int type = e.getEventType();
        if (type == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) {
            String pkg = e.getPackageName() == null ? "" : e.getPackageName().toString();
            String cls = e.getClassName() == null ? "" : e.getClassName().toString();
            String winKey = pkg + "|" + cls + "|" + joinText(e).trim();
            if (!pkg.isEmpty() && !winKey.equals(lastForegroundPkg)) {
                lastForegroundPkg = winKey;
                if (Addons.wants("foreground")) {
                    AccessibilityNodeInfo root = getRootInActiveWindow();
                    addonEvent("foreground", root != null ? root : e.getSource());
                }
            }
        } else if (type == AccessibilityEvent.TYPE_VIEW_TEXT_CHANGED) {
            if (Addons.wants("valueChange")) addonEvent("valueChange", e.getSource());
        } else if (type == AccessibilityEvent.TYPE_VIEW_CLICKED) {
            if (Addons.wants("stateChange")) {
                AccessibilityNodeInfo src = e.getSource();
                if (src != null && src.isCheckable()) addonEvent("stateChange", src);
            }
        } else if (type == AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED && Build.VERSION.SDK_INT >= 30) {
            int types = e.getContentChangeTypes();
            boolean state = (types & AccessibilityEvent.CONTENT_CHANGE_TYPE_STATE_DESCRIPTION) != 0;
            boolean name = (types & AccessibilityEvent.CONTENT_CHANGE_TYPE_CONTENT_DESCRIPTION) != 0;
            if (!state && !name) return;
            if (!Addons.wants("stateChange") && !Addons.wants("valueChange") && !Addons.wants("nameChange")) return;
            AccessibilityNodeInfo src = e.getSource();
            if (src == null || !src.equals(navigator)) return;
            if (state) addonEvent(src.getRangeInfo() != null ? "valueChange" : "stateChange", src);
            if (name) addonEvent("nameChange", src);
        }
    }

    private void speakRaw(String text, boolean interrupt) {
        if (speech != null) speech.speak(text, interrupt, null, false);
    }

    private String m(String key, String fallback) { return NvdaPy.msg(key, fallback); }

    private String describe(AccessibilityNodeInfo n, String reason) {
        if (n == null) return "";
        if (NvdaPy.ready()) {
            String s = NvdaPy.describe(Nodes.toJson(n).toString(), reason);
            if (s != null) return s;
        }
        return Nodes.fallbackDescribe(n);
    }

    /** NVDA-style focus announcement: containers left, containers entered, then the object. */
    /** The list an item is in, or null when it is not in one. A list is a collection with more than
     *  one row, or the view class Android uses for lists, found by walking up from the item. */
    private static AccessibilityNodeInfo listAround(AccessibilityNodeInfo n) {
        AccessibilityNodeInfo p = n == null ? null : n.getParent();
        for (int i = 0; i < 8 && p != null; i++, p = p.getParent()) {
            AccessibilityNodeInfo.CollectionInfo ci = p.getCollectionInfo();
            if (ci != null && ci.getRowCount() > 1) return p;
            String cls = Nodes.str(p.getClassName());
            if (cls.contains("ListView") || cls.contains("RecyclerView")) return p;
        }
        return null;
    }

    /** Whether this item is the last one (dir > 0) or the first (dir < 0) of its list and the list
     *  cannot go on: the size is known, the item is at the end of it, and the list has no scroll in
     *  that direction. Unknown size, or a list that can still scroll, is not an end. */
    private static boolean listExhausted(AccessibilityNodeInfo list, AccessibilityNodeInfo item, int dir) {
        try {
            AccessibilityNodeInfo.CollectionInfo ci = list.getCollectionInfo();
            AccessibilityNodeInfo.CollectionItemInfo cii = item.getCollectionItemInfo();
            if (ci == null || cii == null) return false;
            int rows = ci.getRowCount();
            if (rows <= 0) return false;
            if (dir > 0) {
                if (cii.getRowIndex() != rows - 1) return false;
                return !Nodes.hasAction(list, AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_FORWARD);
            }
            if (cii.getRowIndex() != 0) return false;
            return !Nodes.hasAction(list, AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_BACKWARD);
        } catch (Throwable t) {
            return false;
        }
    }

    /** The boundary and wrap cue: one short tone, the same in both directions, and the line. The
     *  tone is played even when speech is off or another reader is speaking, because then it is the
     *  only feedback there is. Logged, so a device check can read what was said without a voice. */
    private void boundaryCue(int stringId) {
        Sounds.play("navigationBoundary");
        String line = getString(stringId);
        Log.i(TAG, "BOUNDARY: " + line);
        speak(line, true);
    }

    private void announce(AccessibilityNodeInfo n, boolean interrupt, String reason) {
        if (n == null) return;
        if (holdGuardActive() && n.equals(holdGuardNode)) return;
        List<AccessibilityNodeInfo> now = Prefs.reportContainers(this) ? Nodes.containers(n) : new ArrayList<>();
        List<AccessibilityNodeInfo> entered = new ArrayList<>(), exited = new ArrayList<>();
        for (AccessibilityNodeInfo c : now) if (!lastContainers.contains(c)) entered.add(c);
        for (int i = lastContainers.size() - 1; i >= 0; i--) {
            AccessibilityNodeInfo c = lastContainers.get(i);
            if (!now.contains(c)) exited.add(c);
        }
        lastContainers = now;
        String text = null;
        if (NvdaPy.ready()) {
            text = NvdaPy.describeFocus(Nodes.toJson(n).toString(),
                    Nodes.containersJson(entered).toString(), Nodes.containersJson(exited).toString(), reason);
        }
        if (text == null) text = Nodes.fallbackDescribe(n);
        if (Prefs.b(this, "usageHints", false) && n == navigator && !nodeActions.isEmpty() && !text.toLowerCase(java.util.Locale.ROOT).contains("actions available")) {
            text = text + ", actions available";
        }
        if ("focus".equals(reason) || "top".equals(reason) || "bottom".equals(reason) || "quicknav".equals(reason)) addonFocusEvents(n);
        // Before the first unlock the phone's engine cannot start, so the phrase goes to the
        // direct-boot voices, off this thread. Core mode after the unlock is speak()'s business.
        if (lockedNow() && phoneVoiceUnavailable()) {
            final String phrase = text;
            coreSpeech.execute(() -> speakDirectBoot(phrase));
        } else {
            speak(text, interrupt);
        }
    }

    private final List<AccessibilityNodeInfo.AccessibilityAction> nodeActions = new ArrayList<>();
    private int nodeActionIdx = -1;
    private AccessibilityNodeInfo lastActionsNode = null;

    private void refreshNodeActions(AccessibilityNodeInfo n) {
        if (n != null && n.equals(lastActionsNode) && !nodeActions.isEmpty()) return;
        lastActionsNode = n;
        nodeActions.clear();
        nodeActionIdx = -1;
        if (n == null) return;
        collectCustomActions(n);
        if (nodeActions.isEmpty()) {
            AccessibilityNodeInfo p = n.getParent();
            if (p != null && (p.isClickable() || p.isLongClickable())) collectCustomActions(p);
        }
    }

    private void collectCustomActions(AccessibilityNodeInfo n) {
        try {
            List<AccessibilityNodeInfo.AccessibilityAction> list = n.getActionList();
            if (list == null) return;
            java.util.Set<String> seen = new java.util.HashSet<>();
            for (AccessibilityNodeInfo.AccessibilityAction a : list) {
                CharSequence lbl = a.getLabel();
                if (lbl == null) continue;
                String s = lbl.toString().trim();
                if (s.isEmpty()) continue;
                if (seen.add(s.toLowerCase(java.util.Locale.ROOT))) nodeActions.add(a);
            }
        } catch (Throwable ignored) { }
    }

    private boolean cycleNodeAction(boolean forward) {
        if (nodeActions.isEmpty() || navigator == null) return false;
        int n = nodeActions.size();
        if (forward) {
            nodeActionIdx = (nodeActionIdx + 1 > n - 1) ? -1 : nodeActionIdx + 1;
        } else {
            nodeActionIdx = (nodeActionIdx - 1 < -1) ? n - 1 : nodeActionIdx - 1;
        }
        if (nodeActionIdx < 0) {
            speak(getString(R.string.actions_default), true);
        } else {
            CharSequence lbl = nodeActions.get(nodeActionIdx).getLabel();
            speak(lbl != null ? lbl.toString() : getString(R.string.actions_action), true);
        }
        return true;
    }

    private void setNavigator(AccessibilityNodeInfo n, boolean speakIt, boolean interrupt) {
        if (n == null) return;
        AccessibilityNodeInfo lv = Nodes.live(n);
        if (lv != null) n = lv;
        navigator = n;
        refreshNodeActions(n);
        reviewText = textFor(n);
        reviewPos = 0;
        // Speech first: the app that owns the item takes up to 16 ms to answer the focus request.
        if (speakIt) announce(n, interrupt, "focus");
        if (!n.isAccessibilityFocused()) {
            ownFocusTarget = n;
            lastOwnFocusTime = SystemClock.uptimeMillis();   // events our own focus causes do not reset the stop list
            n.performAction(AccessibilityNodeInfo.ACTION_ACCESSIBILITY_FOCUS);
        }
    }

    /** Lists the screen's items while the finger is still drawing its swipe, so the swipe does not
     *  wait for that. A page too long to list in that time is left for the swipe itself. */
    private void listStopsEarly() {
        if (Nodes.lastWalkMs > 150) return;
        AccessibilityNodeInfo root = navRoot();
        if (root != null) Nodes.stops(root);
    }

    private String textFor(AccessibilityNodeInfo n) {
        if (n == null) return "";
        String t = Nodes.str(n.getText());
        if (t.isEmpty()) t = Nodes.name(n);
        return t;
    }

    // ------------------------------------------------------------------ events

    @Override
    public void onAccessibilityEvent(AccessibilityEvent e) {
        try {
            // Remembered before anything else: if the platform takes this service away, the guard
            // needs to know what the person was looking at, and after the unbind there is no way
            // left to ask.
            try { ReaderWatch.noteForeground(e.getPackageName()); } catch (Throwable ignored) { }
            handleEvent(e);
        } catch (Throwable t) {
            Log.e(TAG, "event " + e.getEventType(), t);
        }
    }

    private long lastScrollEventTime, lastBulkContentTime, lastOwnFocusTime, scrollBusyUntil;

    /** 2.2: scrolling fires hundreds of content events. A change that only says "something
     *  below changed" (no text, state, name or pane change) is dropped while the page is
     *  scrolling and at most one is handled every 60 ms otherwise. Nothing that carries
     *  speech, a state or a live region is dropped. */
    private boolean dropNoisyEvent(AccessibilityEvent e, int type) {
        long now = SystemClock.uptimeMillis();
        if (sliderDragging && (type == AccessibilityEvent.TYPE_VIEW_HOVER_ENTER || type == AccessibilityEvent.TYPE_VIEW_HOVER_EXIT
                || type == AccessibilityEvent.TYPE_VIEW_ACCESSIBILITY_FOCUSED || type == AccessibilityEvent.TYPE_VIEW_SCROLLED
                || type == AccessibilityEvent.TYPE_TOUCH_EXPLORATION_GESTURE_START
                || type == AccessibilityEvent.TYPE_TOUCH_EXPLORATION_GESTURE_END)) return true;
        if (type == AccessibilityEvent.TYPE_VIEW_SCROLLED) {
            lastScrollEventTime = now;
            return true;   // nothing in the reader acts on a scroll event itself
        }
        if (type != AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED || Build.VERSION.SDK_INT < 28) return false;
        int types = e.getContentChangeTypes();
        int meaningful = AccessibilityEvent.CONTENT_CHANGE_TYPE_TEXT | AccessibilityEvent.CONTENT_CHANGE_TYPE_CONTENT_DESCRIPTION
                | AccessibilityEvent.CONTENT_CHANGE_TYPE_PANE_TITLE | AccessibilityEvent.CONTENT_CHANGE_TYPE_PANE_APPEARED
                | AccessibilityEvent.CONTENT_CHANGE_TYPE_PANE_DISAPPEARED;
        if (Build.VERSION.SDK_INT >= 30) meaningful |= AccessibilityEvent.CONTENT_CHANGE_TYPE_STATE_DESCRIPTION;
        if ((types & meaningful) != 0) return false;
        // Only "something below changed" is left (a subtree change or no type at all).
        // While the page scrolls it is noise. Afterwards a live region can still use it,
        // so only the untyped ones are thinned out.
        if (now - lastScrollEventTime < 150) return true;
        if ((types & AccessibilityEvent.CONTENT_CHANGE_TYPE_SUBTREE) != 0) return false;
        if (now - lastBulkContentTime < 60) return true;
        lastBulkContentTime = now;
        return false;
    }

    private final Runnable scrollEndClear = Nodes::invalidateStops;

    @Override
    public void onConfigurationChanged(android.content.res.Configuration newConfig) {
        super.onConfigurationChanged(newConfig);
        Nodes.invalidateStops();   // rotation or size change: every bound is different now
    }

    private void handleEvent(AccessibilityEvent e) {
        if (speech == null) return;
        int type = e.getEventType();
        // 2.5: the page changed, so the kept list of swipe stops is no longer trusted. This runs
        // before the noise filter so a dropped event still marks the list as old.
        if (type == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED || type == AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED
                || type == AccessibilityEvent.TYPE_WINDOWS_CHANGED || type == AccessibilityEvent.TYPE_VIEW_SCROLLED) {
            boolean own = SystemClock.uptimeMillis() - lastOwnFocusTime <= 250;
            // Our own focus move only hides content-change noise; window and scroll changes always count.
            if (!own || type != AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED) Nodes.invalidateStops();
            if (type == AccessibilityEvent.TYPE_VIEW_SCROLLED) {
                // the scroll has ended when no more scroll events come: clear again then
                main.removeCallbacks(scrollEndClear);
                main.postDelayed(scrollEndClear, 200);
            }
        }
        // 2.5: this noise filter used to sit under an if that only let window-state events
        // reach it, so scroll and content storms were never thinned. It now sees every event.
        if (dropNoisyEvent(e, type)) return;
        if (type == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED && e.getPackageName() != null
                && !"com.android.systemui".contentEquals(e.getPackageName())) {
            String evPkg = e.getPackageName().toString();
            String evCls = e.getClassName() == null ? "" : e.getClassName().toString();
            boolean isTransientOverlay = evPkg.contains("inputmethod") || evPkg.contains("keyboard")
                    || evPkg.contains("gboard") || evPkg.equals("android")
                    || evPkg.contains("play.games") || evPkg.contains("gms")
                    || evCls.contains("Toast") || evCls.contains("PopupWindow");
            boolean isDlg = (evCls.contains("Dialog") || evCls.contains("Alert")
                    || evCls.contains("Chooser") || evCls.contains("Resolver"))
                    || evPkg.contains("permissioncontroller");
            // Never let a transient keyboard/overlay/toast kick the user out of Gaming Mode!
            if (!isTransientOverlay) {
                // Verify with root window when leaving a game so stray events don't exit Gaming Mode.
                if (gameQuiet && !Prefs.games(this).contains(evPkg) && !isDlg && !evPkg.equals(getPackageName())) {
                    AccessibilityNodeInfo rootW = getRootInActiveWindow();
                    String rootPkg = (rootW != null && rootW.getPackageName() != null) ? rootW.getPackageName().toString() : evPkg;
                    if (Prefs.games(this).contains(rootPkg)) {
                        evPkg = rootPkg;
                    }
                }
                activePkg = evPkg;
            }
            lastWindowEventClass = evCls.isEmpty() ? null : evCls;
            boolean changed = false;
            if (isDlg != inAlertDialog) {
                inAlertDialog = isDlg;
                changed = true;
            }
            if (!isDlg && !isTransientOverlay && inEditField) {
                inEditField = false;
                changed = true;
            }
            lastWindowEventText = joinText(e).trim();
            updateGameQuiet();
            // Sleep mode hands the whole screen to one app: take it back in every other one.
            if ((changed && gameQuiet) || SleepList.sleepsIn(sleepingApps, activePkg) != touchAsleep) applyTouchExploration();
        }
        if (gameQuiet && type != AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) {
            // Gaming mode: watch for an edit box taking or leaving focus and immediately
            // toggle touch exploration so raw touches always pass to the game unless editing.
            try {
                AccessibilityNodeInfo src = e.getSource();
                if (src != null) {
                    boolean imeOpen = false;
                    try {
                        for (AccessibilityWindowInfo w : getWindows()) {
                            if (w.getType() == AccessibilityWindowInfo.TYPE_INPUT_METHOD) { imeOpen = true; break; }
                        }
                    } catch (Throwable ignored) { }
                    boolean nowEdit = imeOpen || (src.isEditable() && (src.isFocused()
                            || type == AccessibilityEvent.TYPE_VIEW_FOCUSED
                            || type == AccessibilityEvent.TYPE_VIEW_CLICKED));
                    if (nowEdit != inEditField) {
                        inEditField = nowEdit;
                        applyTouchExploration();
                    }
                }
            } catch (Throwable ignored) {
            }
        }
        if (sleeping()) return;
        if (Addons.started()) {
            try { addonEventsFor(e); } catch (Throwable t) { Log.w(TAG, "add-on events", t); }
        }
        switch (type) {
            case AccessibilityEvent.TYPE_TOUCH_INTERACTION_START: {
                fingerDown = true;
                touchExploring = false;
                gestureInProgress = false;
                exploreAt = null;
                if (sayAllActive) stopSayAll();
                // Silence the last item now, while Android is still working out the gesture. An engine
                // can take 200 ms to stop, and the next item had to wait for that.
                else if (speech != null && Prefs.tapInterrupt(this)) speech.cancel();
                touchFirstNode = null;
                hoverSpoken = false;
                pageScrollGen++;
                main.post(this::listStopsEarly);
                // Hover state is per-touch: whatever the previous finger hovered - keyboard
                // key or otherwise - is gone now. Without this, a flag left over from the
                // keyboard makes lifts anywhere on screen act like key presses.
                lastHover = null;
                lastHoverIme = false;
                prevImeHover = null;
                lastHoverAt = 0L;
                prevImeHoverAt = 0L;
                long now = SystemClock.uptimeMillis();
                if (tapTracker.onStart(now) == TapTracker.Result.DOUBLE_TAP) {
                    interruptForTap();
                    if (nodeActionIdx >= 0 && nodeActionIdx < nodeActions.size()) {
                        main.post(this::activate);
                    }
                }
                main.removeCallbacks(holdCheck);
                main.postDelayed(holdCheck, TapTracker.HOLD_MS);
                break;
            }
            case AccessibilityEvent.TYPE_TOUCH_EXPLORATION_GESTURE_START:
                touchExploring = true;
                if (tapTracker.touching()) tapTracker.onMoved();   // exploring by touch is not a tap
                break;
            case AccessibilityEvent.TYPE_GESTURE_DETECTION_START:
                gestureInProgress = true;
                tapTracker.onMoved();   // a swipe never interrupts speech by itself
                break;
            case AccessibilityEvent.TYPE_TOUCH_INTERACTION_END:
                fingerDown = false;
                // Lift to type on the on-screen keyboard, like TalkBack. The framework's
                // touch explorer usually performs the lift-activation itself; clicking here
                // as well typed every key twice. Ours is a delayed fallback that only fires
                // when the framework's own click for this key never arrives.
                if (touchExploring && !gestureInProgress && lastHover != null && Prefs.liftToType(this)) {
                    // Lift-to-type applies to the keyboard window ONLY, judged at lift time -
                    // not to wherever the finger happens to be on the rest of the screen.
                    boolean onIme = lastHoverIme;
                    try {
                        AccessibilityWindowInfo w = lastHover.getWindow();
                        if (w != null) onIme = w.getType() == AccessibilityWindowInfo.TYPE_INPUT_METHOD;
                    } catch (Throwable ignored) {
                    }
                    if (onIme) {
                        long liftNow = SystemClock.uptimeMillis();
                        AccessibilityNodeInfo chosenKey = lastHover;
                        if (prevImeHover != null && (liftNow - lastHoverAt < 80L) && (lastHoverAt - prevImeHoverAt >= 45L)) {
                            // Finger slipped to a neighboring key right as it lifted off the glass (e.g. P -> U on Gboard).
                            chosenKey = prevImeHover;
                        }
                        final AccessibilityNodeInfo key = chosenKey;
                        liftTypeKey = key;
                        liftTypeDone = false;
                        main.removeCallbacks(liftTypeFallback);
                        main.postDelayed(liftTypeFallback = () -> {
                            AccessibilityNodeInfo k = liftTypeKey;
                            liftTypeKey = null;
                            if (liftTypeDone || k == null) return;
                            // The framework's own lift-activation usually clicks the key; this
                            // is the fallback. A click action that the key ignores (the delete
                            // key is one) gets a real tap at the key's centre instead, which
                            // every key - delete included - answers to.
                            try {
                                if (!k.performAction(AccessibilityNodeInfo.ACTION_CLICK)) tapKey(k);
                            } catch (Throwable t) {
                                Log.w(TAG, "liftType fallback", t);
                            }
                        }, 90);
                    }
                }
                touchExploring = false;
                followFingers(true);   // the setting may have changed
                tapTracker.onEnd(SystemClock.uptimeMillis());
                main.removeCallbacks(holdCheck);
                touchFirstNode = null;
                break;
            case AccessibilityEvent.TYPE_VIEW_HOVER_ENTER:
                onHover(e);
                break;
            case AccessibilityEvent.TYPE_VIEW_FOCUSED:
                onFocus(e.getSource());
                break;
            case AccessibilityEvent.TYPE_VIEW_ACCESSIBILITY_FOCUSED: {
                AccessibilityNodeInfo src = e.getSource();
                if (src == null) break;
                if (src.equals(ownFocusTarget) || src.equals(navigator)) { ownFocusTarget = null; break; }
                // A late event for an item a fast swipe has already left.
                if (!src.refresh() || !src.isAccessibilityFocused()) break;
                // A list or a table the browser jumped to: its first item, as swipes would reach it.
                if (Nodes.isWebWrapper(src)) {
                    AccessibilityNodeInfo first = null;
                    for (AccessibilityNodeInfo s : Nodes.stops(navRoot())) if (isInside(s, src)) { first = s; break; }
                    if (first != null) { setNavigator(first, true, true); break; }
                }
                // Something else (an app, or the system) moved accessibility focus: follow it, like NVDA's navigator follows focus.
                navigator = src;
                reviewText = textFor(src);
                reviewPos = 0;
                announce(src, true, "focus");
                break;
            }
            case AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED:
                if (e.getContentChangeTypes() == 0 || Build.VERSION.SDK_INT < 28
                        || (e.getContentChangeTypes() & AccessibilityEvent.CONTENT_CHANGE_TYPE_PANE_APPEARED) != 0) {
                    main.removeCallbacks(windowChanged);
                    main.postDelayed(windowChanged, 250);
                }
                break;
            case AccessibilityEvent.TYPE_VIEW_TEXT_CHANGED:
                onTextChanged(e);
                break;
            case AccessibilityEvent.TYPE_VIEW_TEXT_SELECTION_CHANGED:
                onSelectionChanged(e);
                break;
            case AccessibilityEvent.TYPE_VIEW_CLICKED:
                onClicked(e.getSource());
                break;
            case AccessibilityEvent.TYPE_VIEW_SELECTED:
            case AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED:
                onContentChanged(e);
                break;
            case AccessibilityEvent.TYPE_ANNOUNCEMENT:
                if (holdGuardActive() && holdGuardNode != null && joinText(e).equals(Nodes.name(holdGuardNode))) break;
                speak(joinText(e), false);
                break;
            case AccessibilityEvent.TYPE_NOTIFICATION_STATE_CHANGED: {
                boolean isToast = !(e.getParcelableData() instanceof Notification);
                String t = joinText(e);
                // A notification with no text still came from somewhere: name the app, so the
                // person knows something arrived even when the content is empty or private.
                String app = isToast || e.getPackageName() == null ? "" : appLabel(e.getPackageName().toString());
                if (t.isEmpty() && app.isEmpty()) break;
                if (!NotificationSpeech.shouldSpeak(isToast, Prefs.notifications(this))) break;
                speak(NotificationSpeech.announce(app, t), false);
                break;
            }
            default:
                break;
        }
    }

    private static String joinText(AccessibilityEvent e) {
        StringBuilder sb = new StringBuilder();
        for (CharSequence cs : e.getText()) {
            if (cs == null) continue;
            if (sb.length() > 0) sb.append(' ');
            sb.append(cs);
        }
        if (sb.length() == 0 && e.getContentDescription() != null) sb.append(e.getContentDescription());
        return sb.toString().trim();
    }

    private void onHover(AccessibilityEvent e) {
        if (!Prefs.b(this, "exploreByTouch", true) && !Prefs.b(this, "mouseFollow", false)) {
            // Advanced > explore by touch, off (and Mouse > follow the pointer, off):
            // finger or pointer movement stays silent.
            return;
        }
        AccessibilityNodeInfo src = e.getSource();
        AccessibilityNodeInfo stop = Nodes.stopFor(src);
        if (stop == null) {
            // The finger moved onto a gap between keys: lifting there must not type the last key.
            lastHover = null;
            lastHoverIme = false;
            return;
        }
        if (tapTracker.touching()) {
            if (touchFirstNode == null) touchFirstNode = stop;
            else if (!touchFirstNode.equals(stop)) tapTracker.onMoved();
        }
        long nowHover = SystemClock.uptimeMillis();
        if (lastHoverIme && lastHover != null && !stop.equals(lastHover) && (nowHover - lastHoverAt >= 45L)) {
            prevImeHover = lastHover;
            prevImeHoverAt = lastHoverAt;
        }
        lastHover = stop;
        lastHoverAt = nowHover;
        lastHoverIme = false;
        AccessibilityWindowInfo w = stop.getWindow();
        if (w != null && w.getType() == AccessibilityWindowInfo.TYPE_INPUT_METHOD) lastHoverIme = true;
        if (holdGuardActive() && stop.equals(holdGuardNode)) return;
        // The item the navigator is already on is still said once for each new touch.
        if (stop.equals(navigator) && hoverSpoken) return;
        hoverSpoken = true;
        setNavigator(stop, true, true);
    }

    /** Something was said for this touch already. */
    private boolean hoverSpoken;

    private void onFocus(AccessibilityNodeInfo src) {
        if (src == null) return;
        focus = src;
        boolean editable = src.isEditable();
        // NVDA's automatic focus mode: entering an edit field plays the focus mode sound, leaving it the browse mode sound.
        if (Prefs.modeSounds(this)) {
            if (editable && !inEditField) Sounds.play("focusMode");
            else if (!editable && inEditField) Sounds.play("browseMode");
        }
        inEditField = editable;
        if (editable) {
            lastSelNode = src;
            lastSelStart = src.getTextSelectionStart();
            lastSelEnd = src.getTextSelectionEnd();
        }
        if (Nodes.isWebRoot(src)) forgetPlace();   // a new page: swipes start at its top
        if (src.equals(navigator)) return;
        main.removeCallbacks(windowChanged);
        setNavigator(src, true, true);
    }

    private void forgetPlace() {
        lastNavIdx = -1;
        lastNavSig = "";
    }

    private void onWindowSettled() {
        if (speech == null) return;
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) return;
        // Never snap focus back to the window title while actively scrolling!
        if (SystemClock.uptimeMillis() - lastScrollAt < 1200L) return;
        if (navigator != null && navigator.refresh() && navigator.getWindowId() == root.getWindowId()
                && navigator.isVisibleToUser()) {
            return;
        }
        // v0.2 PIN fix: the lock screen refreshes slowly and in several windows. While it is up, keep
        // the navigator on the key it is on, so typing a PIN is not interrupted by a re-read of the screen.
        if (isLocked() && navigator != null && navigator.refresh() && navigator.isVisibleToUser()) return;
        lastContainers = new ArrayList<>();
        forgetPlace();
        StringBuilder sb = new StringBuilder();
        String title = windowTitle();
        long nowWin = SystemClock.uptimeMillis();
        boolean sameWin = !title.isEmpty() && title.equals(lastAnnouncedWinTitle)
                && activePkg.equals(lastAnnouncedWinPkg)
                && (nowWin - lastAnnouncedWinAt < 15000L);
        if (!title.isEmpty() && !sameWin) {
            sb.append(title);
            lastAnnouncedWinTitle = title;
            lastAnnouncedWinPkg = activePkg;
            lastAnnouncedWinAt = nowWin;
        }
        AccessibilityNodeInfo target = root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if (target == null || !target.isVisibleToUser() || !Nodes.hasSpeech(target)) {
            // Settings focuses a wrapper with no name of its own, which was read as "unknown".
            List<AccessibilityNodeInfo> stops = Nodes.stops(root);
            target = stops.isEmpty() ? null : stops.get(0);
        }
        if (target != null) {
            navigator = target;
            reviewText = textFor(target);
            reviewPos = 0;
            ownFocusTarget = target;
            target.performAction(AccessibilityNodeInfo.ACTION_ACCESSIBILITY_FOCUS);
            lastContainers = Nodes.containers(target);
            String d = describe(target, "focus");
            if (!d.isEmpty() && !d.equals(title)) {
                if (sb.length() > 0) sb.append(", ");
                sb.append(d);
            }
        }
        if (sb.length() > 0) speak(sb.toString(), true);
    }

    /** 2.5: never "unknown". The name falls back through: window title, pane title, the app's
     *  label, the package's label, the first text on screen, the class name made readable. */
    private static boolean usable(CharSequence t) {
        if (t == null) return false;
        String x = t.toString().trim();
        return !x.isEmpty() && !x.equalsIgnoreCase("unknown") && !x.equalsIgnoreCase("null");
    }

    private static String humanizeClass(String cls) {
        if (cls == null) return "";
        String c = cls.substring(cls.lastIndexOf('.') + 1).replace("Activity", "").replace("$", " ");
        c = c.replaceAll("([a-z0-9])([A-Z])", "$1 $2").trim();
        return c;
    }

    private String windowTitle() {
        String pkg = null, cls = null, paneTitle = null, firstText = null;
        try {
            for (AccessibilityWindowInfo w : getWindows()) {
                if (!w.isActive()) continue;
                CharSequence t = Build.VERSION.SDK_INT >= 24 ? w.getTitle() : null;
                if (usable(t)) return t.toString().trim();
                AccessibilityNodeInfo r = w.getRoot();
                if (r != null) {
                    if (r.getPackageName() != null) pkg = r.getPackageName().toString();
                    if (Build.VERSION.SDK_INT >= 28 && usable(r.getPaneTitle())) paneTitle = r.getPaneTitle().toString();
                    if (r.getClassName() != null) cls = r.getClassName().toString();
                    if (paneTitle == null) paneTitle = findPaneTitle(r, 0);
                    if (firstText == null) firstText = firstTextOf(r, 0);
                }
            }
        } catch (Exception ignored) {}
        if (paneTitle != null) return paneTitle;
        if (usable(lastWindowEventText)) return lastWindowEventText;
        if (pkg == null && activePkg != null) pkg = activePkg;
        if (pkg != null) {
            String label = appLabel(pkg);
            if (usable(label) && !label.equals(pkg)) return label;
        }
        if (firstText != null) return firstText;
        if (lastWindowEventClass != null && !humanizeClass(lastWindowEventClass).isEmpty()) return humanizeClass(lastWindowEventClass);
        if (pkg != null) return pkg;
        if (cls != null && !humanizeClass(cls).isEmpty()) return humanizeClass(cls);
        return "";
    }

    private String lastWindowEventText, lastWindowEventClass;

    private static String findPaneTitle(AccessibilityNodeInfo n, int depth) {
        if (n == null || depth > 3) return null;
        if (Build.VERSION.SDK_INT >= 28 && usable(n.getPaneTitle())) return n.getPaneTitle().toString();
        for (int i = 0; i < n.getChildCount() && i < 6; i++) {
            String s = findPaneTitle(n.getChild(i), depth + 1);
            if (s != null) return s;
        }
        return null;
    }

    private static String firstTextOf(AccessibilityNodeInfo n, int depth) {
        if (n == null || depth > 6) return null;
        if (usable(n.getText()) && n.isVisibleToUser() && !n.isEditable()) return n.getText().toString().trim();
        for (int i = 0; i < n.getChildCount() && i < 8; i++) {
            String s = firstTextOf(n.getChild(i), depth + 1);
            if (s != null) return s;
        }
        return null;
    }

    private String appLabel(String pkg) {
        try {
            PackageManager pm = getPackageManager();
            return pm.getApplicationLabel(pm.getApplicationInfo(pkg, 0)).toString();
        } catch (Exception e) {
            return pkg;
        }
    }

    private void onTextChanged(AccessibilityEvent e) {
        if (liftTypeKey != null) {
            // The key the finger lifted from produced its letter: whichever click did it
            // was enough, so the fallback must not fire a second one.
            liftTypeDone = true;
            liftTypeKey = null;
            main.removeCallbacks(liftTypeFallback);
        }
        lastTextChange = SystemClock.uptimeMillis();
        List<CharSequence> tl = e.getText();
        String text = tl.isEmpty() || tl.get(0) == null ? "" : tl.get(0).toString();
        String before = e.getBeforeText() == null ? "" : e.getBeforeText().toString();
        int from = e.getFromIndex(), added = e.getAddedCount(), removed = e.getRemovedCount();
        if (from < 0) return;
        // Firefox reports every text a page changes this way. Only text in a field was typed.
        AccessibilityNodeInfo field = e.getSource();
        if (field != null && Nodes.isWeb(field) && !field.isEditable()) return;
        if (e.isPassword()) {
            lastPasswordEvent = SystemClock.uptimeMillis();
            // The lock screen's PIN view sends a second event (1 removed, 1 added) when a digit it showed
            // turns into a dot; that is not a new character, so only plain additions speak.
            // If the fallback star already spoke for this key press, don't speak a second one.
            if (pinStarSpokenAt > 0 && lastPasswordEvent - pinStarSpokenAt < 1500) { pinStarSpokenAt = 0; return; }
            if (added > 0 && removed == 0 && Prefs.typedChars(this)) speakStar();
            return;
        }
        if (Prefs.interruptTyped(this) && added > 0 && speech != null && !sayAllActive) speech.cancel();
        if (added == 1 && removed == 0 && from < text.length()) {
            char c = text.charAt(from);
            if (Addons.wants("typedCharacter") && !NvdaPy.frozen() && !coreMode) {
                final String typedChar = String.valueOf(c);
                final AccessibilityNodeInfo srcNode = e.getSource();
                String js = "";
                try { js = srcNode == null ? "" : Nodes.toJson(srcNode).toString(); } catch (Throwable ignored) {}
                final String nodeJs = js;
                pyThread.execute(() -> {
                    try { Addons.event("typedCharacter", nodeJs, new org.json.JSONObject().put("ch", typedChar).toString()); } catch (Throwable ignored) {}
                });
            }
            boolean wordEnd = !Character.isLetterOrDigit(c);
            if (wordEnd && Prefs.typedWords(this)) {
                int s = from;
                while (s > 0 && Character.isLetterOrDigit(text.charAt(s - 1))) s--;
                String word = text.substring(s, from);
                if (!word.isEmpty()) {
                    speakRaw(word, true);
                    if (!Prefs.typedChars(this)) return;
                    if (Prefs.typedChars(this)) { speakTypedChar(String.valueOf(c), false); return; }
                }
            }
            if (Prefs.typedChars(this)) speakTypedChar(String.valueOf(c), true);
        } else if (added == 0 && removed > 0 && from + removed <= before.length()) {
            String gone = before.substring(from, from + removed);
            if (removed == 1) speakChar(gone);
            else speak(gone, true);
        } else if (added > 1 && from + added <= text.length()) {
            String add = text.substring(from, from + added);
            if (add.length() <= 300) speak(add, true);
        }
    }

    private void speakChar(String c) {
        String s = NvdaPy.ready() ? NvdaPy.speakCharacter(c) : c;
        if (speech != null) speech.speakCharacter(c, s, true); else speakRaw(s == null ? c : s, true);
    }

    /** NVDA's typed-character echo for a password character, without a Python call per key. */
    private void speakStar() {
        if (starText == null && NvdaPy.ready()) starText = NvdaPy.speakCharacter("*");
        String st = starText == null ? "*" : starText;
        if (speech != null) speech.speakCharacter("*", st, true); else speakRaw(st, true);
    }

    private void speakCharQueued(String c) {
        String s = NvdaPy.ready() ? NvdaPy.speakCharacter(c) : c;
        if (speech != null) speech.speakCharacter(c, s, false); else speakRaw(s == null ? c : s, false);
    }

    /** The typed-character echo. The "cap" word belongs to Speech.speakCharacter, which owns the
     *  "Say cap before capitals" setting, so the character comes from Python without it: asking
     *  for NVDA's spelling wording ("cap A") as well said "cap cap A" with the setting on, and
     *  said "cap" with it off. Reading the character at the caret still says "cap A", because
     *  that is not typing and the setting does not speak for it. */
    private void speakTypedChar(String c, boolean interrupt) {
        String s = NvdaPy.ready() ? NvdaPy.spokenCharacter(c) : c;
        if (speech != null) speech.speakCharacter(c, s, interrupt); else speakRaw(s == null ? c : s, interrupt);
    }

    private void onSelectionChanged(AccessibilityEvent e) {
        AccessibilityNodeInfo src = e.getSource();
        int start = e.getFromIndex(), end = e.getToIndex();
        List<CharSequence> tl = e.getText();
        String text = tl.isEmpty() || tl.get(0) == null ? "" : tl.get(0).toString();
        boolean sameNode = src != null && src.equals(lastSelNode);
        int oldStart = lastSelStart, oldEnd = lastSelEnd;
        lastSelNode = src;
        lastSelStart = start;
        lastSelEnd = end;
        if (SystemClock.uptimeMillis() - lastTextChange < 150) return;
        if (!sameNode || start < 0 || e.isPassword()) return;
        if (start == end) {
            if (oldStart == oldEnd) {
                int delta = start - oldStart;
                if (delta == 0) return;
                if (Math.abs(delta) == 1) {
                    // NVDA speaks the character at the caret after moving by character.
                    if (start < text.length()) speakChar(String.valueOf(text.charAt(start)));
                    else speakRaw(m("blank", "blank"), true);
                } else {
                    speak(lineAt(text, start), true);
                }
            } else {
                // A selection was removed.
                int a = Math.min(oldStart, oldEnd), b = Math.max(oldStart, oldEnd);
                if (a >= 0 && b <= text.length() && b > a) {
                    speak(String.format(m("unselected", "unselected %s"), text.substring(a, b)), true);
                }
            }
            return;
        }
        int a = Math.min(start, end), b = Math.max(start, end);
        int oa = Math.min(oldStart, oldEnd), ob = Math.max(oldStart, oldEnd);
        if (b > text.length()) return;
        if (oa >= 0 && a == oa && b > ob && ob >= a) {
            speak(String.format(m("selected", "selected %s"), text.substring(ob, b)), true);
        } else if (oa >= 0 && b == ob && a < oa && oa <= b) {
            speak(String.format(m("selected", "selected %s"), text.substring(a, oa)), true);
        } else if (oa >= 0 && a == oa && b < ob && ob <= text.length()) {
            speak(String.format(m("unselected", "unselected %s"), text.substring(b, ob)), true);
        } else if (oa >= 0 && b == ob && a > oa) {
            speak(String.format(m("unselected", "unselected %s"), text.substring(oa, a)), true);
        } else {
            speak(String.format(m("selected", "selected %s"), text.substring(a, b)), true);
        }
    }

    private static String lineAt(String text, int pos) {
        if (text.isEmpty()) return "";
        pos = Math.max(0, Math.min(pos, text.length()));
        int s = text.lastIndexOf('\n', Math.max(0, pos - 1));
        if (pos > 0 && pos <= text.length() && text.charAt(pos - 1) == '\n') s = pos - 1;
        int e2 = text.indexOf('\n', pos);
        String line = text.substring(s + 1, e2 < 0 ? text.length() : e2);
        return line;
    }

    private void onClicked(AccessibilityNodeInfo src) {
        if (src == null) return;
        if (liftTypeKey != null && src.equals(liftTypeKey)) {
            liftTypeDone = true;
            liftTypeKey = null;
            main.removeCallbacks(liftTypeFallback);
        }
        if (src.isCheckable() || Nodes.hasAction(src, AccessibilityNodeInfo.AccessibilityAction.ACTION_EXPAND)
                || Nodes.hasAction(src, AccessibilityNodeInfo.AccessibilityAction.ACTION_COLLAPSE)) {
            main.postDelayed(() -> speakStateChange(src), 120);
        }
    }

    private void speakStateChange(AccessibilityNodeInfo n) {
        if (n == null || !n.refresh()) return;
        String s = NvdaPy.ready() ? NvdaPy.stateSpeech(Nodes.toJson(n).toString()) : (n.isChecked() ? "checked" : "not checked");
        if (s == null || s.isEmpty()) return;
        String key = n.hashCode() + "|" + s;
        if (key.equals(lastStateSpoken)) return;
        lastStateSpoken = key;
        speak(s, true);
    }

    private void onContentChanged(AccessibilityEvent e) {
        AccessibilityNodeInfo src = e.getSource();
        if (src == null) return;
        AccessibilityNodeInfo.RangeInfo ri = src.getRangeInfo();
        int types = e.getContentChangeTypes();
        if (ri != null) {
            boolean adjustable = Nodes.hasAction(src, AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_FORWARD)
                    || Nodes.hasAction(src, AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_BACKWARD);
            if (src.equals(navigator) || src.isFocused()) {
                if (adjustable) { speakStateChange(src); return; }
            }
            if (!adjustable && Prefs.progressBeeps(this) && src.isVisibleToUser()) {
                double pct = ri.getType() == AccessibilityNodeInfo.RangeInfo.RANGE_TYPE_PERCENT ? ri.getCurrent()
                        : (ri.getMax() > ri.getMin() ? (ri.getCurrent() - ri.getMin()) * 100.0 / (ri.getMax() - ri.getMin()) : -1);
                int p = (int) Math.round(pct);
                if (p >= 0 && p != lastProgress) {
                    lastProgress = p;
                    // NVDA beeps progress bars: 110 Hz * 2^(percent/25), 40 ms.
                    Tones.progress(p);
                }
            }
            return;
        }
        if (e.getEventType() != AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED) return;
        if (Build.VERSION.SDK_INT >= 30 && (types & AccessibilityEvent.CONTENT_CHANGE_TYPE_STATE_DESCRIPTION) != 0
                && src.equals(navigator)) {
            speakStateChange(src);
            return;
        }
        if (Build.VERSION.SDK_INT >= 28 && (types & AccessibilityEvent.CONTENT_CHANGE_TYPE_PANE_TITLE) != 0) {
            String pane = Nodes.str(src.getPaneTitle());
            if (!pane.isEmpty()) speak(pane, false);
            return;
        }
        // Live regions, like NVDA's ARIA live region support.
        int live = (types & (AccessibilityEvent.CONTENT_CHANGE_TYPE_TEXT | AccessibilityEvent.CONTENT_CHANGE_TYPE_SUBTREE)) == 0
                || !Prefs.b(this, Prefs.REPORT_DYNAMIC, true) ? 0 : Nodes.liveSetting(src);
        if (live != 0) {
            String t = Nodes.name(src);
            long now = SystemClock.uptimeMillis();
            if (!t.isEmpty() && (!t.equals(lastLive) || now - lastLiveTime > 2000)) {
                lastLive = t;
                lastLiveTime = now;
                speak(t, live == 2);
            }
        }
    }

    // ------------------------------------------------------------------ navigation

    private AccessibilityNodeInfo navRoot() {
        if (navigator != null && navigator.refresh()) {
            AccessibilityWindowInfo w = navigator.getWindow();
            if (w != null && w.getRoot() != null) return w.getRoot();
        }
        return getRootInActiveWindow();
    }

    /** NVDA's navigatorObject_nextInFlow / previousInFlow (flick right and left in object mode). */
    void moveInFlow(int dir) { moveInFlow(dir, true); }

    void moveInFlow(int dir, boolean allowAutoScroll) {
        AccessibilityNodeInfo root = Nodes.listedRoot(navigator);
        if (root == null) root = navRoot();
        if (root == null) { speak(m("noFocus", "No focus")); Sounds.play("error"); return; }
        List<AccessibilityNodeInfo> stops = Nodes.stops(root);
        if (stops.isEmpty()) { speak(m("noFocus", "No focus")); return; }
        int idx = navigator == null ? -1 : stops.indexOf(navigator);
        if (idx < 0 && !lastNavSig.isEmpty()) {
            for (int si = 0; si < stops.size(); si++) {
                if (lastNavSig.equals(signature(stops.get(si)))) { idx = si; break; }
            }
        }
        int next;
        if (idx < 0 && navigator != null && Nodes.isWebRoot(navigator)) {
            // On the page itself: go to its first item, or back to what is before the page.
            int first = 0;
            while (first < stops.size() && !isInside(stops.get(first), navigator)) first++;
            next = dir > 0 ? first : first - 1;
        } else if (idx < 0) {
            if (lastNavIdx >= 0 && lastNavIdx < stops.size()) {
                next = Math.max(0, Math.min(stops.size() - 1, lastNavIdx + dir));
            } else {
                next = dir > 0 ? 0 : stops.size() - 1;
            }
        } else {
            next = idx + dir;
            lastNavIdx = idx;
            lastNavSig = signature(stops.get(idx));
        }
        // A list is not a screen: leaving one is its own boundary, and it says so before the item
        // outside it is read. It is only claimed when the list is genuinely finished - the size is
        // known, the item is the last row, and the list cannot scroll on to more - because a list
        // that can still load is not at its end and must not say it is.
        if (idx >= 0 && next >= 0 && next < stops.size()) {
            AccessibilityNodeInfo inList = listAround(stops.get(idx));
            AccessibilityNodeInfo nextList = listAround(stops.get(next));
            if (inList != null && (nextList == null || !nextList.equals(inList))) {
                if (dir > 0 && listExhausted(inList, stops.get(idx), 1)) {
                    boundaryCue(R.string.boundary_end_list);
                } else if (dir < 0 && listExhausted(inList, stops.get(idx), -1)) {
                    boundaryCue(R.string.boundary_top_list);
                }
            }
        }
        if (allowAutoScroll && idx >= 0 && leavesPage(stops, idx, next) && scrollPage(stops.get(idx), dir, n -> {
            if (n != null) setNavigator(n, true, true);
            else moveInFlow(dir, false);
        })) return;
        if (allowAutoScroll && autoScroll(stops, idx, next, dir)) return;
        if (next < 0 || next >= stops.size()) {
            // At the edge, scroll the list the navigator is in and look again - up to three
            // rounds, because long pages (web views) often need several scrolls before the
            // next item appears.
            if (idx >= 0 && !Nodes.isWeb(stops.get(idx)) && scrollContaining(stops.get(idx), dir)) {
                scrollSeek(stops.get(idx), dir, 1);
                return;
            }
            // Past the edge of a window, go on to the next window (app, then the navigation
            // bar), in both directions.
            AccessibilityNodeInfo across = neighbourWindowStop(root, dir);
            if (across != null) { setNavigator(across, true, true); return; }
            // The boundary is tied to the gesture, not to arriving. The first swipe past the end
            // says which end it is and stays there: nothing moves, so the line is the whole answer.
            // The second swipe in the same direction wraps, if wrapping is on, and reads the item
            // at the other end; with wrapping off it says the line again and stays, because that
            // is the only thing left to say. The tone goes with every one of them.
            if (edgeSaidDir != dir) {
                boundaryCue(dir > 0 ? R.string.boundary_end : R.string.boundary_top);
                edgeSaidDir = dir;
                return;
            }
            if (!Prefs.b(this, "navWrap", true)) {
                boundaryCue(dir > 0 ? R.string.boundary_end : R.string.boundary_top);
                return;
            }
            Sounds.play("navigationBoundary");
            setNavigator(stops.get(dir > 0 ? 0 : stops.size() - 1), true, false);
            edgeSaidDir = 0;
            return;
        }
        edgeSaidDir = 0;
        setNavigator(stops.get(next), true, true);
    }

    /** The next item is not the page's next one: the page ends here, or goes on out of sight. */
    private static boolean leavesPage(List<AccessibilityNodeInfo> stops, int idx, int next) {
        return Nodes.isWeb(stops.get(idx)) && (next < 0 || next >= stops.size() || !Nodes.isWeb(stops.get(next))
                || Nodes.skipped(idx, next, next - idx));
    }

    /** Counts page scrolls; a touch or a key raises it, and the scroll under way then says nothing. */
    private int pageScrollGen;

    /** Chrome lists only the part of a page that is on the screen. This scrolls the page and hands
     *  over the item after (or before) {@code edge}, or null when the page has no more. False when
     *  the page cannot scroll at all. */
    private boolean scrollPage(AccessibilityNodeInfo edge, int dir, java.util.function.Consumer<AccessibilityNodeInfo> then) {
        if (!Prefs.autoScroll(this)) return false;
        AccessibilityNodeInfo p = edge;
        for (int i = 0; i < 60 && p != null && Nodes.isWeb(p); i++, p = p.getParent()) {
            if (!Nodes.hasAction(p, dir > 0 ? AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_FORWARD
                    : AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_BACKWARD) || p.getRangeInfo() != null) continue;
            if (!p.performAction(dir > 0 ? AccessibilityNodeInfo.ACTION_SCROLL_FORWARD
                    : AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD)) continue;
            lastScrollAt = SystemClock.uptimeMillis();
            int gen = ++pageScrollGen;
            long start = lastScrollAt;
            main.postDelayed(() -> afterPageScroll(edge, dir, then, gen, start), 80);
            return true;
        }
        return false;
    }

    private void afterPageScroll(AccessibilityNodeInfo edge, int dir, java.util.function.Consumer<AccessibilityNodeInfo> then,
            int gen, long start) {
        if (gen != pageScrollGen) return;
        Nodes.invalidateStops();
        List<AccessibilityNodeInfo> stops = Nodes.stops(navRoot());
        int at = stops.indexOf(edge), next = at + dir;
        if (at >= 0 && !leavesPage(stops, at, next)) { then.accept(stops.get(next)); return; }
        // Firefox lists what came into sight only some time after it has scrolled.
        if (SystemClock.uptimeMillis() - start < (lastScrollEventTime > start ? 2000 : 600)) {
            main.postDelayed(() -> afterPageScroll(edge, dir, then, gen, start), 60);
            return;
        }
        // The old edge is out of sight: go on with the first item that is in sight.
        AccessibilityNodeInfo n = at < 0 ? pageEdge(stops, -dir) : next >= 0 && next < stops.size() ? stops.get(next) : null;
        then.accept(n != null && Nodes.isWeb(n) ? n : null);
    }

    /** The page's first item (dir below 0) or last one in this list, or null without a page. */
    private static AccessibilityNodeInfo pageEdge(List<AccessibilityNodeInfo> stops, int dir) {
        for (int i = dir < 0 ? 0 : stops.size() - 1; i >= 0 && i < stops.size(); i -= dir) {
            if (Nodes.isWeb(stops.get(i))) return stops.get(i);
        }
        return null;
    }

    /** Swiping past the edge of a window. The main app screen never leads into the status bar
     *  or the navigation bar by swiping (2.2): those bars are reached on purpose, with the
     *  "Focus navigation bar" and "Focus status bar" commands. Once focus is on one of those
     *  bars, swiping past its edge goes back to the main app screen: its first item when
     *  moving forward, its last item when moving back. */
    private AccessibilityNodeInfo neighbourWindowStop(AccessibilityNodeInfo currentRoot, int dir) {
        try {
            AccessibilityWindowInfo cur = null;
            AccessibilityWindowInfo app = null;
            List<List<AccessibilityNodeInfo>> panes = new ArrayList<>();
            List<android.graphics.Rect> places = new ArrayList<>();
            int at = -1;
            for (AccessibilityWindowInfo w : getWindows()) {
                AccessibilityNodeInfo r = w.getRoot();
                if (r == null) continue;
                if (r.equals(currentRoot)) cur = w;
                if (w.getType() == AccessibilityWindowInfo.TYPE_APPLICATION
                        && !(Build.VERSION.SDK_INT >= 26 && w.isInPictureInPictureMode())) {
                    List<AccessibilityNodeInfo> in = Nodes.stops(r);
                    if (!in.isEmpty()) {
                        android.graphics.Rect b = new android.graphics.Rect();
                        w.getBoundsInScreen(b);
                        if (r.equals(currentRoot)) at = panes.size();
                        panes.add(in);
                        places.add(b);
                    }
                }
                if (w.getType() == AccessibilityWindowInfo.TYPE_APPLICATION && (app == null || w.isActive())) app = w;
            }
            // Beside another app window, such as the two halves of Settings on a tablet.
            int[] tops = new int[places.size()], lefts = new int[places.size()];
            for (int i = 0; i < tops.length; i++) { tops[i] = places.get(i).top; lefts[i] = places.get(i).left; }
            int to = FlowLogic.nextWindow(tops, lefts, at, dir, Prefs.b(this, "navWrap", true),
                    getResources().getConfiguration().getLayoutDirection() == android.view.View.LAYOUT_DIRECTION_RTL);
            if (to >= 0) return panes.get(to).get(dir > 0 ? 0 : panes.get(to).size() - 1);
            // Only a system bar leads back to the app. An app window never leads to a bar.
            if (cur == null || cur.getType() != AccessibilityWindowInfo.TYPE_SYSTEM || app == null) return null;
            List<AccessibilityNodeInfo> s = Nodes.stops(app.getRoot());
            if (!s.isEmpty()) return dir > 0 ? s.get(0) : s.get(s.size() - 1);
        } catch (Exception ex) {
            Log.w(TAG, "neighbourWindowStop", ex);
        }
        return null;
    }

    /** On purpose: moves the navigator to the status bar or the navigation bar. */
    void focusSystemBar(boolean status) {
        try {
            android.graphics.Rect b = new android.graphics.Rect();
            int screenH = getResources().getDisplayMetrics().heightPixels;
            for (AccessibilityWindowInfo w : getWindows()) {
                if (w.getType() != AccessibilityWindowInfo.TYPE_SYSTEM || w.getRoot() == null) continue;
                w.getBoundsInScreen(b);
                boolean top = b.centerY() < screenH / 3;
                if (top != status) continue;
                List<AccessibilityNodeInfo> s = Nodes.stops(w.getRoot());
                if (s.isEmpty()) continue;
                setNavigator(s.get(0), true, true);
                return;
            }
        } catch (Exception ex) {
            Log.w(TAG, "focusSystemBar", ex);
        }
        speak(status ? m("noStatusBar", "The status bar is not available") : m("noNavBar", "The navigation bar is not available"));
    }

    /** After a page scroll, look for the next item; if it still is not there, scroll once
     *  more (up to three rounds), then say no next / wrap as usual. */
    private void scrollSeek(AccessibilityNodeInfo from, int dir, int attempt) {
        main.postDelayed(() -> {
            Nodes.invalidateStops();
            AccessibilityNodeInfo r = navRoot();
            List<AccessibilityNodeInfo> s2 = Nodes.stops(r);
            int i2 = navigator == null ? -1 : s2.indexOf(navigator);
            int n2 = i2 + dir;
            if (i2 >= 0 && n2 >= 0 && n2 < s2.size()) {
                setNavigator(s2.get(n2), true, true);
                return;
            }
            if (attempt < 2 && scrollContaining(from, dir)) {
                scrollSeek(from, dir, attempt + 1);
                return;
            }
            if (attempt < 2 && navigator != null) {
                // The scroll landed but the item list has not caught up yet; wait once more.
                scrollSeek(from, dir, attempt + 1);
                return;
            }
            AccessibilityNodeInfo across = neighbourWindowStop(r, dir);
            if (across != null) { setNavigator(across, true, true); return; }
            if (Prefs.b(this, "navWrap", true) && !s2.isEmpty()) {
                setNavigator(dir > 0 ? s2.get(0) : s2.get(s2.size() - 1), true, true);
                return;
            }
            speak(dir > 0 ? m("noNext", "No next") : m("noPrevious", "No previous"));
        }, 200);
    }

    private boolean scrollContaining(AccessibilityNodeInfo n, int dir) {
        AccessibilityNodeInfo p = n;
        for (int i = 0; i < 20 && p != null; i++) {
            if (p.isScrollable()) {
                long now = SystemClock.uptimeMillis();
                if (now < scrollBusyUntil) return true;   // one scroll at a time
                scrollBusyUntil = now + 250;
                Nodes.invalidateStops();
                AccessibilityNodeInfo lp = Nodes.live(p);
                if (lp == null) return false;
                p = lp;
                return p.performAction(dir > 0 ? AccessibilityNodeInfo.ACTION_SCROLL_FORWARD : AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD);
            }
            p = p.getParent();
        }
        return false;
    }

    /** NVDA's navigatorObject_parent (flick up in object mode). */
    void moveToParent() {
        if (navigator == null) { speak(m("noFocus", "No focus")); return; }
        AccessibilityNodeInfo p = navigator.getParent();
        while (p != null && !p.isVisibleToUser()) p = p.getParent();
        if (p == null) { speak(m("noContaining", "No containing object")); return; }
        navigator = p;
        ownFocusTarget = p;
        p.performAction(AccessibilityNodeInfo.ACTION_ACCESSIBILITY_FOCUS);
        reviewText = textFor(p);
        reviewPos = 0;
        String text = NvdaPy.ready() ? NvdaPy.describe(Nodes.containerJson(p).toString(), "query") : "";
        if (text == null || text.isEmpty()) text = describe(p, "query");
        if (Nodes.isReportableContainer(p) || text.isEmpty()) {
            String rt = NvdaPy.ready() ? NvdaPy.describeFocus("{}", new JSONArray().put(Nodes.containerJson(p)).toString(), "[]", "query") : "";
            if (rt != null && !rt.trim().isEmpty()) text = rt.replaceAll(",\\s*$", "");
        }
        speak(text.isEmpty() ? Nodes.simpleClass(p) : text, true);
    }

    /** NVDA's navigatorObject_firstChild (flick down in object mode). */
    void moveToFirstChild() {
        if (navigator == null) { speak(m("noFocus", "No focus")); return; }
        List<AccessibilityNodeInfo> inside = new ArrayList<>();
        for (int i = 0; i < navigator.getChildCount(); i++) {
            List<AccessibilityNodeInfo> s = Nodes.stops(navigator.getChild(i));
            if (!s.isEmpty()) { inside.add(s.get(0)); break; }
        }
        if (inside.isEmpty()) { speak(_noChildren()); return; }
        setNavigator(inside.get(0), true, true);
    }

    private String _noChildren() { return getString(R.string.no_children); }

    /** Moves the review cursor or the caret by character, word or line (text mode). */
    void moveText(int granularity, int dir) {
        AccessibilityNodeInfo n = navigator;
        if (n != null && n.isEditable() && n.isFocused()) {
            Bundle b = new Bundle();
            b.putInt(AccessibilityNodeInfo.ACTION_ARGUMENT_MOVEMENT_GRANULARITY_INT, granularity);
            b.putBoolean(AccessibilityNodeInfo.ACTION_ARGUMENT_EXTEND_SELECTION_BOOLEAN, false);
            boolean ok = n.performAction(dir > 0 ? AccessibilityNodeInfo.ACTION_NEXT_AT_MOVEMENT_GRANULARITY
                    : AccessibilityNodeInfo.ACTION_PREVIOUS_AT_MOVEMENT_GRANULARITY, b);
            if (!ok) speak(dir > 0 ? m("bottom", "bottom") : m("top", "top"));
            return;
        }
        if (n != null) {
            n.refresh();
            String t = textFor(n);
            if (!t.equals(reviewText)) { reviewText = t; reviewPos = 0; }
        }
        String t = reviewText;
        if (t.isEmpty()) { speakRaw(m("blank", "blank"), true); return; }
        if (granularity == AccessibilityNodeInfo.MOVEMENT_GRANULARITY_CHARACTER) {
            int np = reviewPos + dir;
            if (np < 0 || np >= t.length()) { speak(dir > 0 ? m("bottom", "bottom") : m("top", "top")); speakCharQueued(String.valueOf(t.charAt(reviewPos))); return; }
            reviewPos = np;
            speakChar(String.valueOf(t.charAt(reviewPos)));
        } else if (granularity == AccessibilityNodeInfo.MOVEMENT_GRANULARITY_WORD) {
            int p = reviewPos;
            if (dir > 0) {
                while (p < t.length() && !Character.isWhitespace(t.charAt(p))) p++;
                while (p < t.length() && Character.isWhitespace(t.charAt(p))) p++;
                if (p >= t.length()) { speak(m("bottom", "bottom")); return; }
            } else {
                while (p > 0 && !Character.isWhitespace(t.charAt(p - 1))) p--;
                if (p == 0 && reviewPos == 0) { speak(m("top", "top")); return; }
                p--;
                while (p > 0 && Character.isWhitespace(t.charAt(p))) p--;
                while (p > 0 && !Character.isWhitespace(t.charAt(p - 1))) p--;
                p = Math.max(0, p);
            }
            reviewPos = p;
            int e2 = p;
            while (e2 < t.length() && !Character.isWhitespace(t.charAt(e2))) e2++;
            speak(t.substring(p, e2), true);
        } else {
            int lineStart = t.lastIndexOf('\n', Math.max(0, reviewPos - 1));
            if (reviewPos > 0 && t.charAt(reviewPos - 1) == '\n') lineStart = reviewPos - 1;
            int ls = lineStart + 1;
            int np;
            if (dir > 0) {
                int nl = t.indexOf('\n', reviewPos);
                if (nl < 0) { speak(m("bottom", "bottom")); speak(lineAt(t, reviewPos), false); return; }
                np = nl + 1;
            } else {
                if (ls == 0) { speak(m("top", "top")); speak(lineAt(t, reviewPos), false); return; }
                int prevStart = t.lastIndexOf('\n', ls - 2);
                np = prevStart + 1;
            }
            reviewPos = Math.max(0, Math.min(np, t.length() - 1));
            String line = lineAt(t, reviewPos);
            speak(line.isEmpty() ? m("blank", "blank") : line, true);
        }
    }

    // ------------------------------------------------------------------ say all

    void sayAll() {
        AccessibilityNodeInfo root = navRoot();
        if (root == null) return;
        List<AccessibilityNodeInfo> stops = Nodes.stops(root);
        speech.cancel();
        sayAllRead = 0;
        sayAllCapped = false;
        int at = navigator == null ? -1 : stops.indexOf(navigator);
        // An item that has been scrolled away: read from the top of what the page shows.
        if (at < 0) at = Math.max(0, stops.indexOf(pageEdge(stops, -1)));
        sayAllFrom(stops, at);
    }

    private void sayAllFrom(List<AccessibilityNodeInfo> stops, int idx) {
        int end = idx;
        // A page is read to its end, not on into the browser's own buttons.
        while (end < stops.size() && (end == idx || !leavesPage(stops, end - 1, end))) end++;
        List<AccessibilityNodeInfo> part = new ArrayList<>(stops.subList(idx, end));
        if (part.isEmpty()) return;
        // A page that loads more as it scrolls would otherwise be read for ever: the reading has
        // a limit, and the last part it may speak is cut to fit (issue #21).
        final int allowed = SayAllLimit.allow(sayAllRead, part.size());
        if (allowed <= 0) { sayAllActive = false; return; }
        sayAllCapped = SayAllLimit.atLimit(sayAllRead, allowed);
        if (allowed < part.size()) part = new ArrayList<>(part.subList(0, allowed));
        sayAllRead += allowed;
        // The describing thread reads this part, so it is final: it is the cut list, not the page's.
        final List<AccessibilityNodeInfo> list = part;
        sayAllList = list;
        sayAllActive = true;
        final int gen = ++sayAllGen;
        // Describing a stop is a synchronous call into Python, and there can be hundreds of
        // them: done up front, the reader said nothing at all until the last one was described,
        // so a long document was a long silence before the first word. The first few stops are
        // described now and the rest while the reading is going, which is what the user hears.
        int first = Math.min(SAY_ALL_HEAD_STOPS, list.size());
        for (int i = 0; i < first; i++) {
            speech.speak(describeStop(list, i), false, "sayall-" + i, true);
        }
        if (list.size() <= first) return;
        pyThread.execute(() -> {
            for (int i = first; i < list.size(); i++) {
                if (gen != sayAllGen || !sayAllActive) return;
                final String text = describeStop(list, i);
                final int at = i;
                main.post(() -> {
                    if (gen != sayAllGen || !sayAllActive) return;
                    speech.speak(text, false, "sayall-" + at, true);
                });
            }
        });
    }

    /** One stop's words, with a blank for the stops that say nothing, so the reading keeps its
     *  place in the list and the utterance ids still line up with it. */
    private String describeStop(List<AccessibilityNodeInfo> list, int i) {
        String d = "";
        try {
            d = describe(list.get(i), "sayall");
        } catch (Throwable t) {
            Log.w(TAG, "say all describe", t);
        }
        return d.isEmpty() ? " " : d;
    }

    private void stopSayAll() {
        if (!sayAllActive) return;
        sayAllActive = false;
        sayAllList = null;
        sayAllGen++;
        if (speech != null) speech.cancel();
    }

    private void onUtteranceStart(String id) {
        if (!sayAllActive || id == null || !id.startsWith("sayall-") || sayAllList == null) return;
        try {
            int i = Integer.parseInt(id.substring(7));
            AccessibilityNodeInfo n = sayAllList.get(i);
            navigator = n;
            reviewText = textFor(n);
            reviewPos = 0;
            ownFocusTarget = n;
            n.performAction(AccessibilityNodeInfo.ACTION_ACCESSIBILITY_FOCUS);
            lastContainers = Nodes.containers(n);
        } catch (Exception ignored) {}
    }

    private void onUtteranceDone(String id) {
        if (sayAllActive && sayAllList != null && ("sayall-" + (sayAllList.size() - 1)).equals(id)) {
            final int gen = sayAllGen;
            main.post(() -> sayAllNextPart(gen));
        }
        if (speech != null) speech.unduckIfIdle();
    }

    /** The part of the page on the screen has been read: scroll and read on, until the page ends. */
    private void sayAllNextPart(int gen) {
        if (gen != sayAllGen || !sayAllActive || sayAllList == null) return;
        if (sayAllCapped) {
            // It stopped with the page still loading more, so it says why: a silence where the
            // page had more to give reads as the reader having broken, not as the end.
            sayAllActive = false;
            sayAllList = null;
            speak(getString(R.string.say_all_limit), true);
            return;
        }
        boolean scrolls = scrollPage(sayAllList.get(sayAllList.size() - 1), 1, n -> {
            if (gen != sayAllGen || !sayAllActive) return;
            List<AccessibilityNodeInfo> stops = Nodes.stops(navRoot());
            int at = n == null ? -1 : stops.indexOf(n);
            if (at >= 0) sayAllFrom(stops, at);
            else sayAllActive = false;
        });
        if (!scrolls) sayAllActive = false;
    }

    // ------------------------------------------------------------------ commands

    /** A command with NVDA's description, so input help can say what a gesture or key does. */
    private static final class Cmd {
        final String description;
        final Runnable action;
        Cmd(String d, Runnable a) { description = d; action = a; }
    }

    private final Map<String, Cmd> commands = new LinkedHashMap<>();

    private void ensureCommands() {
        if (!commands.isEmpty()) return;
        commands.put("next", new Cmd(getString(R.string.cmd_next), () -> { if (rotorStep(1)) return; if (textMode) moveText(AccessibilityNodeInfo.MOVEMENT_GRANULARITY_CHARACTER, 1); else moveInFlow(1); }));
        commands.put("previous", new Cmd(getString(R.string.cmd_previous), () -> { if (rotorStep(-1)) return; if (textMode) moveText(AccessibilityNodeInfo.MOVEMENT_GRANULARITY_CHARACTER, -1); else moveInFlow(-1); }));
        commands.put("rotorNext", new Cmd(getString(R.string.cmd_rotor_next), () -> cycleRotor(1)));
        commands.put("rotorPrevious", new Cmd(getString(R.string.cmd_rotor_previous), () -> cycleRotor(-1)));
        commands.put("up", new Cmd(getString(R.string.cmd_up), () -> { if (textMode) moveText(AccessibilityNodeInfo.MOVEMENT_GRANULARITY_LINE, -1); else moveToParent(); }));
        commands.put("down", new Cmd(getString(R.string.cmd_down), () -> { if (textMode) moveText(AccessibilityNodeInfo.MOVEMENT_GRANULARITY_LINE, 1); else moveToFirstChild(); }));
        commands.put("top", new Cmd(getString(R.string.cmd_top), this::goTop));
        commands.put("bottom", new Cmd(getString(R.string.cmd_bottom), this::goBottom));
        commands.put("nextWord", new Cmd(getString(R.string.cmd_next_word), () -> moveText(AccessibilityNodeInfo.MOVEMENT_GRANULARITY_WORD, 1)));
        commands.put("previousWord", new Cmd(getString(R.string.cmd_previous_word), () -> moveText(AccessibilityNodeInfo.MOVEMENT_GRANULARITY_WORD, -1)));
        commands.put("objNext", new Cmd(getString(R.string.cmd_obj_next), () -> moveInFlow(1)));
        commands.put("objPrevious", new Cmd(getString(R.string.cmd_obj_previous), () -> moveInFlow(-1)));
        commands.put("objParent", new Cmd(getString(R.string.cmd_obj_parent), this::moveToParent));
        commands.put("objChild", new Cmd(getString(R.string.cmd_obj_child), this::moveToFirstChild));
        commands.put("menu", new Cmd(getString(R.string.cmd_menu), this::openMenu));
        commands.put("healthScan", new Cmd(getString(R.string.menu_health_scan), this::runHealthScanService));
        commands.put("touchMode", new Cmd(getString(R.string.cmd_touch_mode), this::toggleTouchMode));
        commands.put("stop", new Cmd(getString(R.string.cmd_stop), () -> { stopSayAll(); if (speech != null) speech.cancel(); }));
        commands.put("sayAll", new Cmd(getString(R.string.cmd_say_all), this::sayAll));
        commands.put("focus", new Cmd(getString(R.string.cmd_report_focus), this::reportFocus));
        commands.put("current", new Cmd(getString(R.string.cmd_current), () -> {
            // As in NVDA, pressing it twice quickly spells the current item.
            long now = SystemClock.uptimeMillis();
            boolean twice = now - lastCurrentPress < 600;
            lastCurrentPress = twice ? 0 : now;
            if (twice) { spellCurrent(); return; }
            if (navigator != null) { navigator.refresh(); speak(describe(navigator, "query")); }
        }));
        commands.put("title", new Cmd(getString(R.string.cmd_title), () -> speak(windowTitle())));
        commands.put("readWindow", new Cmd(getString(R.string.cmd_read_window), this::readWindow));
        commands.put("activate", new Cmd(getString(R.string.cmd_activate), this::activate));
        commands.put("nodeActions", new Cmd(getString(R.string.cmd_node_actions), this::openNodeActionsMenu));
        commands.put("speechMode", new Cmd(getString(R.string.cmd_speech_mode), this::cycleSpeechMode));
        commands.put("focusNavBar", new Cmd(getString(R.string.cmd_focus_nav_bar), () -> focusSystemBar(false)));
        commands.put("focusStatusBar", new Cmd(getString(R.string.cmd_focus_status_bar), () -> focusSystemBar(true)));
        commands.put("symbolLevel", new Cmd(getString(R.string.cmd_symbol_level), this::cycleSymbolLevel));
        commands.put("typedChars", new Cmd(getString(R.string.cmd_typed_chars), () -> toggleEcho(Prefs.TYPED_CHARS, true, "typedCharsFmt", "Speak typed characters {mode}")));
        commands.put("typedWords", new Cmd(getString(R.string.cmd_typed_words), () -> toggleEcho(Prefs.TYPED_WORDS, false, "typedWordsFmt", "Speak typed words {mode}")));
        commands.put("time", new Cmd(getString(R.string.cmd_time), this::reportTime));
        commands.put("date", new Cmd(getString(R.string.cmd_date), () ->
                speakRaw(DateFormat.getDateInstance(DateFormat.FULL).format(new Date()), true)));
        commands.put("fasterSpeech", new Cmd(getString(R.string.cmd_faster), () -> changeRate(10)));
        commands.put("slowerSpeech", new Cmd(getString(R.string.cmd_slower), () -> changeRate(-10)));
        commands.put("battery", new Cmd(getString(R.string.cmd_battery), this::reportBattery));
        commands.put("inputHelp", new Cmd(getString(R.string.cmd_input_help), this::toggleInputHelp));
        commands.put("passThrough", new Cmd(getString(R.string.cmd_pass_through), this::togglePassThrough));
        commands.put("quit", new Cmd(getString(R.string.cmd_quit), this::quitPressed));
        commands.put("console", new Cmd(getString(R.string.cmd_console), this::openConsole));
        commands.put("speechViewer", new Cmd(getString(R.string.cmd_speech_viewer), () -> openActivity(SpeechViewerActivity.class)));
        commands.put("settings", new Cmd(getString(R.string.cmd_settings), () -> openActivity(SettingsActivity.class)));
        commands.put("back", new Cmd(getString(R.string.cmd_back), () -> { if (menuOverlay != null) overlayMenuBack(); else performGlobalAction(GLOBAL_ACTION_BACK); }));
        commands.put("home", new Cmd(getString(R.string.cmd_home), () -> { dismissOverlayMenu(); performGlobalAction(GLOBAL_ACTION_HOME); }));
        commands.put("recents", new Cmd(getString(R.string.cmd_recents), () -> performGlobalAction(GLOBAL_ACTION_RECENTS)));
        commands.put("notifications", new Cmd(getString(R.string.cmd_notifications), () -> performGlobalAction(GLOBAL_ACTION_NOTIFICATIONS)));
        commands.put("ringNext", new Cmd(getString(R.string.cmd_ring_next), () -> moveRing(1)));
        commands.put("ringPrevious", new Cmd(getString(R.string.cmd_ring_previous), () -> moveRing(-1)));
        commands.put("ringUp", new Cmd(getString(R.string.cmd_ring_up), () -> adjustRing(1)));
        commands.put("ringDown", new Cmd(getString(R.string.cmd_ring_down), () -> adjustRing(-1)));
        commands.put("spell", new Cmd(getString(R.string.cmd_spell), this::spellCurrent));
        commands.put("clipboard", new Cmd(getString(R.string.cmd_read_clipboard), this::readClipboard));
        commands.put("copyLastPhrase", new Cmd(getString(R.string.cmd_copy_last), this::copyLastPhrase));
        commands.put("historyPrevious", new Cmd(getString(R.string.cmd_history_previous), () -> stepSpeechHistory(-1)));
        commands.put("historyNext", new Cmd(getString(R.string.cmd_history_next), () -> stepSpeechHistory(1)));
        commands.put("sleepMode", new Cmd(getString(R.string.cmd_sleep_mode), this::toggleSleepMode));
        commands.put("addGame", new Cmd(getString(R.string.cmd_add_game), this::toggleGame));
        // v0.2 commands
        commands.put("clearEdit", new Cmd(getString(R.string.cmd_clear_edit), this::clearEdit));
        commands.put("paste", new Cmd(getString(R.string.cmd_paste), this::pasteCmd));
        commands.put("copy", new Cmd(getString(R.string.cmd_copy), () -> clipAction(AccessibilityNodeInfo.ACTION_COPY, R.string.copied, "copy")));
        commands.put("cut", new Cmd(getString(R.string.cmd_cut), () -> clipAction(AccessibilityNodeInfo.ACTION_CUT, R.string.cut_done, "copy")));
        commands.put("selectAll", new Cmd(getString(R.string.cmd_select_all), this::selectAll));
        commands.put("scrollForward", new Cmd(getString(R.string.cmd_scroll_forward), () -> scrollCmd(1)));
        commands.put("scrollBackward", new Cmd(getString(R.string.cmd_scroll_backward), () -> scrollCmd(-1)));
        commands.put("autoScroll", new Cmd(getString(R.string.cmd_auto_scroll), () -> toggle(Prefs.AUTO_SCROLL, true, R.string.auto_scroll_on, R.string.auto_scroll_off)));
        commands.put("tapInterrupt", new Cmd(getString(R.string.cmd_tap_interrupt), () -> toggle(Prefs.TAP_INTERRUPT, true, R.string.tap_interrupt_on, R.string.tap_interrupt_off)));
        commands.put("sayCap", new Cmd(getString(R.string.cmd_say_cap), () -> toggle(Prefs.SAY_CAP, false, R.string.say_cap_on, R.string.say_cap_off)));
        commands.put("inputGestures", new Cmd(getString(R.string.cmd_input_gestures), () -> openActivity(InputGesturesActivity.class)));
        commands.put("addonStore", new Cmd(getString(R.string.cmd_addon_store), () -> openActivity(AddonStoreActivity.class)));
        commands.put("quickSettings", new Cmd(getString(R.string.cmd_quick_settings), () -> performGlobalAction(GLOBAL_ACTION_QUICK_SETTINGS)));
    }

    private boolean addonKeyInProgress;

    private void run(String id) {
        ensureCommands();
        Cmd c = commands.get(id);
        if (c == null) return;
        if (inputHelp && !"inputHelp".equals(id)) {
            speak(c.description);
            return;
        }
        // 2.5: an add-on script bound to the keyboard gesture of this command (for example
        // "kb:NVDA+s" for the speech mode) also runs when the command comes from a touch
        // gesture or from Input gestures. If it handles it, the built-in command is skipped.
        if (Addons.started() && !addonKeyInProgress) {
            String ident = keyboardEquivalent(id);
            if (ident != null) {
                addonKeyInProgress = true;
                try {
                    Addons.GestureResult ar = Addons.gesture(ident, ident.substring(3));
                    if (ar.failedAddon != null) reportAddonFailure(ar.failedAddon, ar.reason);
                    if (ar.handled) return;
                } finally { addonKeyInProgress = false; }
            }
        }
        try {
            c.action.run();
        } catch (Throwable t) {
            Log.e(TAG, "command " + id, t);
            Sounds.play("error");
        }
    }

    public void runCommand(String id) { main.post(() -> run(id)); }

    /** NVDA's description of a command, for Input gestures; null when unknown. */
    public String commandDescription(String id) {
        ensureCommands();
        Cmd c = commands.get(id);
        return c == null ? null : c.description;
    }

    /** Input gestures saved a change: read the gesture map again on the next gesture. */
    public void reloadGestures() { main.post(() -> { gestureOverrides = null; keyOverrides = null; }); }

    private void reportFocus() {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        AccessibilityNodeInfo f = root == null ? null : root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if (f == null) f = navigator;
        if (f == null) { speak(m("noFocus", "No focus")); return; }
        speak(describe(f, "query"));
    }

    private void readWindow() {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) return;
        final List<AccessibilityNodeInfo> stops = Nodes.stops(root);
        final int gen = ++sayAllGen;
        // Same stall as Say All: every stop was described before anything was said. The start of
        // the window is described now and spoken, the rest while it is being read.
        StringBuilder sb = new StringBuilder(windowTitle());
        int i = 0;
        for (; i < stops.size() && sb.length() < 600; i++) {
            String d = describe(stops.get(i), "sayall");
            if (!d.isEmpty()) sb.append(", ").append(d);
        }
        speak(sb.toString());
        if (i >= stops.size()) return;
        final int from = i;
        pyThread.execute(() -> {
            StringBuilder more = new StringBuilder();
            for (int j = from; j < stops.size(); j++) {
                if (gen != sayAllGen) return;
                String d = describe(stops.get(j), "sayall");
                if (!d.isEmpty()) more.append(more.length() == 0 ? "" : ", ").append(d);
                if (more.length() >= 1500) {
                    final String chunk = more.toString();
                    more.setLength(0);
                    main.post(() -> { if (gen == sayAllGen) speech.speak(chunk, false, null, true); });
                }
            }
            final String chunk = more.toString();
            if (chunk.length() > 0) {
                main.post(() -> { if (gen == sayAllGen) speech.speak(chunk, false, null, true); });
            }
        });
    }


    /** Real TalkBack-style Actions dialog: lists all custom actions on the focused node so you can
     *  run Uninstall, Add to Home screen, Reply, Forward, etc. with normal working double-tap. */
    private void openNodeActionsMenu() {
        AccessibilityNodeInfo target = Nodes.live(navigator);
        if (target == null) { speak(getString(R.string.actions_none_focused), true); return; }
        refreshNodeActions(target);
        if (nodeActions.isEmpty()) {
            speak(getString(R.string.actions_none_available), true);
            return;
        }
        final AccessibilityNodeInfo nodeRef = target;
        final List<AccessibilityNodeInfo.AccessibilityAction> acts = new ArrayList<>(nodeActions);
        final String[] labels = new String[acts.size()];
        for (int i = 0; i < acts.size(); i++) {
            CharSequence l = acts.get(i).getLabel();
            labels[i] = l != null ? l.toString() : "Action " + (i + 1);
        }
        main.post(() -> {
            try {
                android.app.AlertDialog dlg = new android.app.AlertDialog.Builder(
                        new android.view.ContextThemeWrapper(this, android.R.style.Theme_DeviceDefault_Dialog_Alert))
                        .setTitle(R.string.actions_title)
                        .setItems(labels, (d, which) -> {
                            int aid = acts.get(which).getId();
                            main.postDelayed(() -> {
                                AccessibilityNodeInfo liveTarget = Nodes.live(nodeRef);
                                AccessibilityNodeInfo runOn = liveTarget != null ? liveTarget : nodeRef;
                                if (!runOn.performAction(aid)) {
                                    AccessibilityNodeInfo p = runOn.getParent();
                                    if (p == null || !p.performAction(aid)) Sounds.play("error");
                                }
                            }, 180);
                        })
                        .setNegativeButton("Cancel", null)
                        .create();
                if (dlg.getWindow() != null) {
                    // The accessibility overlay type works from API 22 and needs no permission, so
                    // it replaces the SYSTEM_ALERT_WINDOW fallback this used to need below 26.
                    dlg.getWindow().setType(android.view.WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY);
                }
                dlg.show();
            } catch (Throwable t) {
                Log.w(TAG, "openNodeActionsMenu", t);
                speak(getString(R.string.actions_open_failed), true);
            }
        });
    }

    private void activate() {
        AccessibilityNodeInfo n = Nodes.live(navigator);
        if (n == null) { if (navigator != null) { navigator = null; nodeActions.clear(); nodeActionIdx = -1; speak(m("itemGone", "That item changed. Swipe to find it again."), true); Sounds.play("error"); } return; }
        navigator = n;
        if (Nodes.isWeb(n) && !n.isEditable()) {
            String before = Nodes.name(n);
            main.postDelayed(() -> speakNewName(n, before, true), 350);
        }
        if (nodeActionIdx >= 0 && nodeActionIdx < nodeActions.size()) {
            AccessibilityNodeInfo.AccessibilityAction act = nodeActions.get(nodeActionIdx);
            nodeActionIdx = -1;
            int aid = act.getId();
            if (n.performAction(aid)) return;
            AccessibilityNodeInfo p = n.getParent();
            if (p != null && p.performAction(aid)) return;
            Sounds.play("error");
            return;
        }
        if (isLocked() && isPinKey(n)) {
            // v0.2 PIN fix: the lock screen's PIN view only reports typed digits while it has focus,
            // and on the lock screen it usually does not, so a typed digit was silent. When no password
            // event follows the press, speak NVDA's star for it.
            // The press itself is never delayed or repeated: the click below runs at once, and this
            // only schedules a light check that speaks at most one star per press.
            final long pressed = SystemClock.uptimeMillis();
            main.postDelayed(() -> {
                if (lastPasswordEvent < pressed && Prefs.typedChars(this)) {
                    pinStarSpokenAt = SystemClock.uptimeMillis();
                    speakStar();
                }
            }, 300);
        }
        if (!n.performAction(AccessibilityNodeInfo.ACTION_CLICK)) {
            AccessibilityNodeInfo p = n.getParent();
            for (int i = 0; i < 5 && p != null; i++) {
                if (p.isClickable() && p.performAction(AccessibilityNodeInfo.ACTION_CLICK)) return;
                p = p.getParent();
            }
            Sounds.play("error");
        }
    }

    /** A web button that is now called something else, such as Play that became Pause. */
    private void speakNewName(AccessibilityNodeInfo n, String before, boolean again) {
        if (!n.equals(navigator) || !n.refresh()) return;
        String now = Nodes.name(n);
        if (!now.isEmpty() && !now.equals(before)) {
            reviewText = textFor(n);
            reviewPos = 0;
            speak(now, false);
        } else if (again) {
            main.postDelayed(() -> speakNewName(n, before, false), 900);
        }
    }

    private void toggleTouchMode() {
        textMode = !textMode;
        if (textMode && navigator != null) { reviewText = textFor(navigator); reviewPos = 0; }
        speak(textMode ? m("textMode", "text mode") : m("objectMode", "object mode"));
    }

    private void cycleSpeechMode() {
        String cur = Prefs.speechMode(this);
        String next = "talk".equals(cur) ? "beeps" : "beeps".equals(cur) ? "off" : "talk";
        Prefs.get(this).edit().putString(Prefs.SPEECH_MODE, next).apply();
        String label = m("mode" + Character.toUpperCase(next.charAt(0)) + next.substring(1), next);
        String msg = m("speechModeFmt", "Speech mode {mode}").replace("{mode}", label);
        // NVDA always speaks the speech mode change, even when switching to off or beeps.
        if (speech != null) {
            Prefs.get(this).edit().putString(Prefs.SPEECH_MODE, "talk").commit();
            speech.speak(msg, true, null, false);
            Prefs.get(this).edit().putString(Prefs.SPEECH_MODE, next).apply();
        }
    }

    private void cycleSymbolLevel() {
        int[] levels = {0, 100, 200, 300};
        int cur = Prefs.symbolLevel(this), idx = 0;
        for (int i = 0; i < levels.length; i++) if (levels[i] == cur) idx = i;
        int next = levels[(idx + 1) % levels.length];
        Prefs.get(this).edit().putInt(Prefs.SYMBOL_LEVEL, next).apply();
        NvdaPy.applyConfig(this);
        speakRaw(String.format(m("symbolLevelFmt", "Symbol level %s"), m("symbolLevel" + next, String.valueOf(next))), true);
    }

    private void toggleEcho(String key, boolean def, String fmtKey, String fallback) {
        boolean v = !Prefs.b(this, key, def);
        Prefs.get(this).edit().putBoolean(key, v).apply();
        NvdaPy.applyConfig(this);
        String mode = v ? m("echoAlways", "Always") : m("echoOff", "Off");
        speakRaw(m(fmtKey, fallback).replace("{mode}", mode), true);
    }

    private void reportTime() {
        long now = SystemClock.uptimeMillis();
        Date d = new Date();
        if (now - lastTimePress < 600) {
            speakRaw(DateFormat.getDateInstance(DateFormat.FULL).format(d), true);
        } else {
            speakRaw(android.text.format.DateFormat.getTimeFormat(this).format(d), true);
        }
        lastTimePress = now;
    }

    /** Faster or slower speech in one step, with the new speed spoken in the new speed. */
    private void changeRate(int delta) {
        int v = Math.max(0, Math.min(100, Prefs.i(this, Prefs.RATE, 50) + delta));
        Prefs.get(this).edit().putInt(Prefs.RATE, v).apply();
        if (speech != null) speech.applyVoice();
        speakRaw(getString(R.string.speed_now, v), true);
    }

    private void reportBattery() {
        Intent b = registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        if (b == null) { speak(m("noBattery", "No system battery")); return; }
        int level = b.getIntExtra(BatteryManager.EXTRA_LEVEL, -1), scale = b.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
        int plugged = b.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0);
        int pct = scale > 0 ? Math.round(level * 100f / scale) : level;
        String s = String.format(m("percentFmt", "%d percent"), pct) + ", " + (plugged != 0 ? m("plugged", "Plugged in") : m("unplugged", "Unplugged"));
        speakRaw(s, true);
    }

    private void toggleInputHelp() {
        inputHelp = !inputHelp;
        speakRaw(inputHelp ? m("inputHelpOn", "input help on").replace("{gestureKeys}", "NVDA+1") : m("inputHelpOff", "input help off"), true);
    }

    private void togglePassThrough() {
        passThrough = !passThrough;
        if (Prefs.modeSounds(this)) Sounds.play(passThrough ? "focusMode" : "browseMode");
        else speakRaw(passThrough ? m("focusMode", "focus mode") : m("browseMode", "browse mode"), true);
    }

    private void quitPressed() {
        long now = SystemClock.uptimeMillis();
        if (now - lastQuitPress < 2000) {
            exitScreenReader(false);
        } else {
            speakRaw(getString(R.string.press_again_to_exit), true);
        }
        lastQuitPress = now;
    }

    private long lastCurrentPress = 0;

    // ---- v0.2: read clipboard and sleep mode ----------------------------------------------------

    /** Android only lets the app in front read the clipboard, so a see-through screen reads it. */
    private int historyPos = -1;
    private long historyTime = 0;

    /** Speech history: step back (-1) or forward (+1) through what was said. Starts from the
     *  latest phrase; after a pause of ten seconds it starts from the latest one again.
     *  The phrases read out here are not added to the history again. */
    private void stepSpeechHistory(int dir) {
        java.util.List<String> hist = new java.util.ArrayList<>();
        for (String h : SpeechHistory.snapshot()) if (h != null && !h.trim().isEmpty()) hist.add(h);
        if (hist.isEmpty()) { speak(getString(R.string.history_empty), true); return; }
        long now = SystemClock.uptimeMillis();
        if (historyPos < 0 || historyPos >= hist.size() || now - historyTime > 10000) historyPos = hist.size() - 1;
        else {
            int np = historyPos + dir;
            if (np < 0) { speak(getString(R.string.history_oldest), true); historyTime = now; return; }
            if (np >= hist.size()) { speak(getString(R.string.history_newest), true); historyTime = now; return; }
            historyPos = np;
        }
        historyTime = now;
        Speech.keepOutOfHistory = true;
        try { speak(hist.get(historyPos), true); } finally { Speech.keepOutOfHistory = false; }
    }

    /** Copies the last phrase NVDA spoke to the clipboard (NVDA's copy-last-phrase). */
    private void copyLastPhrase() {
        java.util.List<String> hist = SpeechHistory.snapshot();
        String last = "";
        for (int i = hist.size() - 1; i >= 0; i--) {
            String s = hist.get(i);
            if (s != null && !s.trim().isEmpty()) { last = s; break; }
        }
        if (last.isEmpty()) { speak(m("clipboardEmpty", "There is no text on the clipboard"), true); return; }
        pyCopyToClip(last);
        main.post(() -> Sounds.play("clipboardPush"));
        speak(getString(R.string.copied_last), true);
    }

    private void readClipboard() {
        Intent i = new Intent(this, ClipboardActivity.class);
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_NO_ANIMATION);
        try { startActivity(i); } catch (Throwable t) { speakRaw(m("clipboardEmpty", "There is no text on the clipboard"), true); }
    }

    /** Called by ClipboardActivity with the clipboard text, or null when there is none. */
    void reportClipboard(CharSequence text) {
        String s = text == null ? "" : text.toString();
        // What the see-through screen saw becomes the mirror, whatever it is.
        clipboardMirrored(s);
        if (s.trim().isEmpty()) { speakRaw(m("clipboardEmpty", "There is no text on the clipboard"), true); return; }
        if (s.length() > 1024) {
            speakRaw(m("clipboardLargeFmt", "The clipboard contains a large amount of text. It is %s character long").replace("%s", String.valueOf(s.length())), true);
            return;
        }
        speakRaw(s, true);
    }

    private final java.util.Set<String> sleepingApps = new java.util.HashSet<>();

    /** Reads the apps the user put to sleep out of the preferences. Called at start and again
     *  when the device is unlocked, because before the first unlock /data is still encrypted
     *  and the real preferences cannot be read. */
    private void loadSleepingApps() {
        try {
            java.util.Set<String> saved = Prefs.sleepingApps(this);
            sleepingApps.clear();
            sleepingApps.addAll(saved);
        } catch (Throwable t) { Log.w(TAG, "sleeping apps", t); }
    }
    private String activePkg = "";
    private String lastAnnouncedWinTitle = "";
    private String lastAnnouncedWinPkg = "";
    private long lastAnnouncedWinAt = 0L;
    private volatile long lastAddonSpeechAt = 0L;
    private String lastNavSig = "";
    private volatile long lastScrollAt = 0L;
    private int lastNavIdx = -1;
    /** Gaming mode: while the app on screen is one the user marked as a game, NVDA stays
     *  quiet (until an edit box appears) and gestures reach the game instead of NVDA. */
    private boolean gameQuiet = false;
    private volatile boolean exiting = false;
    private boolean inAlertDialog = false;

    /** NVDA's sleep mode, per app: Nvidiator stays quiet in that app. Gestures still work so you
     *  can turn it off again (Android can't hand them to the app while the screen reader is on). */
    private void toggleSleepMode() {
        String pkg = activePkg;
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root != null && root.getPackageName() != null) pkg = root.getPackageName().toString();
        if (pkg == null || pkg.isEmpty() || pkg.equals(getPackageName())) return;
        boolean on = !SleepList.sleepsIn(sleepingApps, pkg);
        java.util.Set<String> next = SleepList.withToggled(sleepingApps, pkg);
        sleepingApps.clear();
        sleepingApps.addAll(next);
        // Written now, not at exit: the process can be killed at any moment, and a sleep list
        // that comes back empty at the next start is the bug this replaces.
        Prefs.get(this).edit().putStringSet(Prefs.SLEEPING_APPS, new java.util.HashSet<>(next)).apply();
        activePkg = pkg;
        applyTouchExploration();
        speakDirect(m(on ? "sleepOn" : "sleepOff", on ? "Sleep mode on" : "Sleep mode off"), true);
    }

    private boolean sleeping() {
        if (SleepList.sleepsIn(sleepingApps, activePkg)) return true;
        // Gaming mode never silences speech feedback; it only suspends touch exploration and gestures.
        return false;
    }

    /** Recomputes gaming-mode silence for the app now on screen and says one line at each
     *  change, so the player always knows whether NVDA is listening. */
    private void updateGameQuiet() {
        boolean was = gameQuiet;
        gameQuiet = Prefs.gamingMode(this) && Prefs.games(this).contains(activePkg);
        if (gameQuiet && !was) speakDirect(m("gameQuietOn", getString(R.string.game_quiet_on)), true);
        else if (!gameQuiet && was) speakDirect(m("gameQuietOff", getString(R.string.game_quiet_off)), true);
        if (gameQuiet != was) applyTouchExploration();
    }

    /** Real direct touch (like iOS VoiceOver direct touch): in a game, touch exploration
     *  is switched OFF at the system level, so the game receives the finger's raw touches.
     *  NVDA's touch gestures are suspended with it; the keyboard shortcuts (NVDA+S, the
     *  NVDA menu) still work, because the keyboard path never needed exploration. */

    private AccessibilityManager.AccessibilityServicesStateChangeListener readersListener;

    private void watchOtherReaders() {
        if (Build.VERSION.SDK_INT < 33) return;
        AccessibilityManager am = (AccessibilityManager) getSystemService(Context.ACCESSIBILITY_SERVICE);
        if (am == null) return;
        readersListener = m -> takeTouchBack();
        am.addAccessibilityServicesStateChangeListener(getMainExecutor(), readersListener);
        takeTouchBack();
    }

    private void takeTouchBack() {
        // Once more when the other reader has had time to shut down.
        releaseGestures();
        main.removeCallbacks(releaseGesturesLater);
        main.postDelayed(releaseGesturesLater, 1500);
    }

    private final Runnable releaseGesturesLater = this::releaseGestures;

    /** TalkBack finds gestures itself and tells Android not to. When it is turned off, Android
     *  goes on waiting for it, and touch is dead for every other reader. Registering for the
     *  gestures and letting go of them gives them back to Android; letting go alone does nothing. */
    private void releaseGestures() {
        if (Build.VERSION.SDK_INT < 33) return;
        try {
            AccessibilityManager am = (AccessibilityManager) getSystemService(Context.ACCESSIBILITY_SERVICE);
            List<String> exploring = new ArrayList<>();
            for (AccessibilityServiceInfo s : am.getEnabledAccessibilityServiceList(AccessibilityServiceInfo.FEEDBACK_ALL_MASK)) {
                if ((s.flags & AccessibilityServiceInfo.FLAG_REQUEST_TOUCH_EXPLORATION_MODE) == 0) continue;
                android.content.ComponentName cn = android.content.ComponentName.unflattenFromString(s.getId());
                exploring.add(cn == null ? s.getId() : cn.flattenToString());
            }
            followFingers(false);
            otherReaderTouches = ReaderSwitch.touchTaken(exploring, self(this).flattenToString());
            if (otherReaderTouches) return;
            android.accessibilityservice.TouchInteractionController touch =
                    getTouchInteractionController(android.view.Display.DEFAULT_DISPLAY);
            touch.registerCallback(null, new android.accessibilityservice.TouchInteractionController.Callback() {
                @Override public void onMotionEvent(android.view.MotionEvent e) { }
                @Override public void onStateChanged(int state) { }
            });
            touch.unregisterAllCallbacks();
            followFingers(true);
        } catch (Throwable t) {
            Log.w(TAG, "release gestures", t);
        }
    }

    private boolean otherReaderTouches;
    private android.accessibilityservice.TouchInteractionController fingerSource;
    private android.graphics.PointF exploreAt;   // where exploring began
    private final Runnable fingersTick = this::tickFingers;

    /** Reads touch gestures from the fingers, or leaves them to Android. */
    private void followFingers(boolean follow) {
        if (Build.VERSION.SDK_INT < 33) return;
        follow = follow && !shutdownDone && !otherReaderTouches && !touchHandedOver && Prefs.splitTap(this);
        if (follow == (fingerSource != null)) return;
        try {
            if (!follow) {
                android.accessibilityservice.TouchInteractionController was = fingerSource;
                fingerSource = null;
                main.removeCallbacks(fingersTick);
                fingers.reset();
                was.unregisterAllCallbacks();
                return;
            }
            fingerSource = getTouchInteractionController(android.view.Display.DEFAULT_DISPLAY);
            fingerSource.registerCallback(null, new android.accessibilityservice.TouchInteractionController.Callback() {
                @Override public void onMotionEvent(android.view.MotionEvent e) { onFingers(e); }
                @Override public void onStateChanged(int state) {
                    if (state == android.accessibilityservice.TouchInteractionController.STATE_DELEGATING) fingers.reset();
                }
            });
        } catch (Throwable t) {
            fingerSource = null;
            Log.w(TAG, "follow fingers", t);
        }
    }

    private void onFingers(android.view.MotionEvent e) {
        if (e.getActionMasked() == android.view.MotionEvent.ACTION_DOWN) {   // the screen may have been turned
            android.util.DisplayMetrics dm = new android.util.DisplayMetrics();
            getSystemService(android.view.WindowManager.class).getDefaultDisplay().getRealMetrics(dm);
            android.view.ViewConfiguration vc = android.view.ViewConfiguration.get(this);
            fingers.screen(dm.densityDpi / 2.54f, vc.getScaledTouchSlop(), vc.getScaledDoubleTapSlop(), dm.heightPixels);
        }
        int n = e.getPointerCount();
        int[] ids = new int[n];
        float[] xs = new float[n], ys = new float[n];
        for (int i = 0; i < n; i++) { ids[i] = e.getPointerId(i); xs[i] = e.getX(i); ys[i] = e.getY(i); }
        fingers.event(e.getActionMasked(), e.getEventTime(), e.getPointerId(e.getActionIndex()), n, ids, xs, ys);
        waitForFingers();
    }

    private void tickFingers() {
        fingers.tick(SystemClock.uptimeMillis());
        waitForFingers();
    }

    private void waitForFingers() {
        main.removeCallbacks(fingersTick);
        long at = fingers.deadline();
        // After a busy moment, events that already wait are read before the time is up.
        if (at >= 0) main.postAtTime(() -> { if (fingers.deadline() == at) main.post(fingersTick); }, at);
    }

    private final Fingers fingers = new Fingers(new Fingers.Out() {
        /** Android refuses a request that comes too late, when the touch has just ended. */
        private void ask(Runnable request) {
            try { if (fingerSource != null) request.run(); } catch (IllegalStateException e) { Log.w(TAG, "touch", e); }
        }
        @Override public void explore() {
            if (exploreAt == null) exploreAt = new android.graphics.PointF(fingers.x(), fingers.y());
            ask(() -> fingerSource.requestTouchExploration());
        }
        @Override public void gesture(String key) {
            gestureInProgress = true;
            tapTracker.onMoved();   // a swipe never interrupts speech by itself
            handleGesture(key);
        }
        @Override public void click() { ask(() -> fingerSource.performClick()); }
        @Override public void longClick() { ask(() -> fingerSource.performLongClickAndStartDrag()); }
        @Override public void splitTap() { pressUnderFinger(); }
        @Override public void drag(int finger) { ask(() -> fingerSource.requestDragging(finger)); }
        @Override public void passThrough() { ask(() -> fingerSource.requestDelegating()); }
    });

    /** A split tap: one finger rests on an item and another one taps. */
    private void pressUnderFinger() {
        // The keyboard typed the key when exploring ended: lifting the finger must not type it again.
        if (lastHoverIme && Prefs.liftToType(this)) { lastHover = null; return; }
        if (navigator == null) return;
        if (lastHover != null ? !navigator.equals(lastHover) : hoverSpoken || !touchedAgain()) return;
        interruptForTap();
        activate();
    }

    /** Chrome does not report a touch on the item it reported last, only one on the page. */
    private boolean touchedAgain() {
        if (exploreAt == null || !Nodes.isWeb(navigator) || !navigator.refresh()) return false;
        android.graphics.Rect r = new android.graphics.Rect();
        navigator.getBoundsInScreen(r);
        return r.contains((int) exploreAt.x, (int) exploreAt.y);
    }

    /** The screen was handed to a sleeping app when touch was last set up. */
    private boolean touchAsleep;
    /** The app on screen, a game or a sleeping app, gets the fingers. */
    private boolean touchHandedOver;

    private void applyTouchExploration() {
        try {
            AccessibilityServiceInfo info = getServiceInfo();
            if (info == null) return;
            boolean inGame = gameQuiet && !inEditField && !inAlertDialog;
            boolean inSleep = SleepList.sleepsIn(sleepingApps, activePkg);
            touchAsleep = inSleep;
            boolean explore = !inGame && !inSleep;
            touchHandedOver = !explore;
            followFingers(explore);
            int flags = info.flags;
            if (Build.VERSION.SDK_INT >= 30) {
                // On Android 11+ (API 30+), keep FLAG_REQUEST_TOUCH_EXPLORATION_MODE active and use
                // full-screen passthrough regions to route 100% of raw touches to the foreground game
                // without breaking Android's touch input dispatcher.
                flags |= AccessibilityServiceInfo.FLAG_REQUEST_TOUCH_EXPLORATION_MODE
                        | AccessibilityServiceInfo.FLAG_REQUEST_MULTI_FINGER_GESTURES
                        | AccessibilityServiceInfo.FLAG_REQUEST_2_FINGER_PASSTHROUGH;
                info.flags = flags;
                setServiceInfo(info);
                try {
                    android.graphics.Region reg;
                    if (!explore) {
                        android.util.DisplayMetrics dm = getResources().getDisplayMetrics();
                        reg = new android.graphics.Region(0, 0, dm.widthPixels, dm.heightPixels);
                    } else {
                        reg = new android.graphics.Region();
                    }
                    setTouchExplorationPassthroughRegion(android.view.Display.DEFAULT_DISPLAY, reg);
                    setGestureDetectionPassthroughRegion(android.view.Display.DEFAULT_DISPLAY, new android.graphics.Region());
                } catch (Throwable ignored) { }
            } else {
                if (explore) {
                    flags |= AccessibilityServiceInfo.FLAG_REQUEST_TOUCH_EXPLORATION_MODE;
                } else {
                    flags &= ~AccessibilityServiceInfo.FLAG_REQUEST_TOUCH_EXPLORATION_MODE;
                }
                info.flags = flags;
                setServiceInfo(info);
            }
        } catch (Throwable t) {
            Log.w(TAG, "explore toggle", t);
        }
    }

    /** Tools, Gaming mode: marks or unmarks the app on screen as a game. */
    private void toggleGame() {
        String pkg = activePkg;
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root != null && root.getPackageName() != null) pkg = root.getPackageName().toString();
        if (pkg == null || pkg.isEmpty() || pkg.equals(getPackageName())) {
            speakDirect(m("gameNoneHere", getString(R.string.game_none_here)), true);
            return;
        }
        java.util.Set<String> games = Prefs.games(this);
        boolean on = !games.contains(pkg);
        if (on) games.add(pkg); else games.remove(pkg);
        Prefs.get(this).edit().putStringSet(Prefs.GAMES, games).apply();
        activePkg = pkg;
        updateGameQuiet();
        if (!gameQuiet) speakDirect(m(on ? "gameAdded" : "gameRemoved",
                getString(on ? R.string.game_added : R.string.game_removed)), true);
    }

    public void pyToggleGame() { main.post(this::toggleGame); }

    /** In a game NVDA's gestures would steal the controls, so the one-finger swipes are
     *  replayed as plain touches the game itself understands. The menu gestures keep
     *  working so there is always a way back. */
    private void passthrough(String key) {
        try {
            int w = getResources().getDisplayMetrics().widthPixels;
            int h = getResources().getDisplayMetrics().heightPixels;
            android.graphics.Path p = new android.graphics.Path();
            long ms = 260;
            switch (key) {
                case "swipeLeft": p.moveTo(w * 0.8f, h / 2f); p.lineTo(w * 0.15f, h / 2f); break;
                case "swipeRight": p.moveTo(w * 0.2f, h / 2f); p.lineTo(w * 0.85f, h / 2f); break;
                case "swipeUp": p.moveTo(w / 2f, h * 0.8f); p.lineTo(w / 2f, h * 0.15f); break;
                case "swipeDown": p.moveTo(w / 2f, h * 0.2f); p.lineTo(w / 2f, h * 0.85f); break;
                default: return;
            }
            android.accessibilityservice.GestureDescription.Builder gb =
                    new android.accessibilityservice.GestureDescription.Builder();
            gb.addStroke(new android.accessibilityservice.GestureDescription.StrokeDescription(p, 0, ms));
            dispatchGesture(gb.build(), null, null);
        } catch (Throwable t) {
            Log.w(TAG, "passthrough", t);
        }
    }


    private void spellCurrent() {
        String t = navigator == null ? "" : textFor(navigator);
        if (t.isEmpty()) return;
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < Math.min(t.length(), 200); i++) {
            String c = NvdaPy.ready() ? NvdaPy.speakCharacter(String.valueOf(t.charAt(i))) : String.valueOf(t.charAt(i));
            if (sb.length() > 0) sb.append(", ");
            sb.append(c);
        }
        speakRaw(sb.toString(), true);
    }

    // NVDA's synth settings ring (NVDA+Ctrl+arrows): rate, pitch, volume.
    private static final String[] RING = {Prefs.RATE, Prefs.PITCH, Prefs.VOLUME};

    private String ringLabel(int i) {
        return getString(new int[]{R.string.ring_rate, R.string.ring_pitch, R.string.ring_volume}[i]);
    }

    private void moveRing(int dir) {
        settingsRingIndex = (settingsRingIndex + dir + RING.length) % RING.length;
        String k = RING[settingsRingIndex];
        speakRaw(ringLabel(settingsRingIndex) + " " + Prefs.i(this, k, k.equals(Prefs.VOLUME) ? 100 : 50), true);
    }

    private void adjustRing(int dir) {
        String k = RING[settingsRingIndex];
        int v = Math.max(0, Math.min(100, Prefs.i(this, k, k.equals(Prefs.VOLUME) ? 100 : 50) + dir * 5));
        Prefs.get(this).edit().putInt(k, v).apply();
        if (speech != null) speech.applyVoice();
        speakRaw(String.valueOf(v), true);
    }


    // ------------------------------------------------------------------ v0.2 helpers

    /** Double tap, or double tap and hold: stop speech now, and don't re-read the item under the finger. */
    private void interruptForTap() {
        if (!Prefs.tapInterrupt(this)) return;
        stopSayAll();
        if (speech != null) speech.cancel();
        holdGuardNode = navigator;
        holdGuardUntil = SystemClock.uptimeMillis() + 2500;
    }

    private boolean holdGuardActive() {
        if (holdGuardUntil == 0) return false;
        if (SystemClock.uptimeMillis() > holdGuardUntil) { holdGuardUntil = 0; holdGuardNode = null; return false; }
        return true;
    }

    private boolean isLocked() {
        KeyguardManager km = (KeyguardManager) getSystemService(Context.KEYGUARD_SERVICE);
        return km != null && km.isKeyguardLocked();
    }

    /** A digit key on the lock screen's PIN pad: its label starts with a digit (\"2 ABC\"), or its id is keyN. */
    private static boolean isPinKey(AccessibilityNodeInfo n) {
        String id = n.getViewIdResourceName();
        if (id != null && id.matches(".*:id/key[0-9]$")) return true;
        String label = Nodes.name(n);
        return label != null && !label.isEmpty() && Character.isDigit(label.charAt(0)) && label.length() <= 12;
    }

    private void registerV02Receivers() {
        screenReceiver = new BroadcastReceiver() {
            @Override public void onReceive(Context c, Intent i) { onScreenEvent(i.getAction()); }
        };
        IntentFilter f = new IntentFilter();
        f.addAction(Intent.ACTION_SCREEN_OFF);
        f.addAction(Intent.ACTION_SCREEN_ON);
        f.addAction(Intent.ACTION_USER_PRESENT);
        f.addAction(Intent.ACTION_POWER_CONNECTED);
        f.addAction(Intent.ACTION_POWER_DISCONNECTED);
        f.addAction(Intent.ACTION_BATTERY_LOW);
        try { registerReceiver(screenReceiver, f); } catch (Throwable t) { Log.w(TAG, "screen receiver", t); screenReceiver = null; }
        // Connected and disconnected sounds for audio devices (headphones, Bluetooth, USB). No permission needed.
        AudioManager am = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
        if (am != null) {
            audioDevices = new AudioDeviceCallback() {
                @Override public void onAudioDevicesAdded(AudioDeviceInfo[] d) {
                    // The callback first reports every device already there; skip that.
                    if (!audioDevicesPrimed) { audioDevicesPrimed = true; return; }
                    if (hasUserDevice(d) && Prefs.connectionSounds(NvidiatorService.this)) Sounds.play("connected");
                }
                @Override public void onAudioDevicesRemoved(AudioDeviceInfo[] d) {
                    if (hasUserDevice(d) && Prefs.connectionSounds(NvidiatorService.this)) Sounds.play("disconnected");
                }
            };
            am.registerAudioDeviceCallback(audioDevices, main);
        }
    }

    private static boolean hasUserDevice(AudioDeviceInfo[] d) {
        for (AudioDeviceInfo i : d) {
            int t = i.getType();
            if (t != AudioDeviceInfo.TYPE_BUILTIN_SPEAKER && t != AudioDeviceInfo.TYPE_BUILTIN_EARPIECE
                    && t != AudioDeviceInfo.TYPE_BUILTIN_MIC && t != AudioDeviceInfo.TYPE_TELEPHONY
                    && t != AudioDeviceInfo.TYPE_UNKNOWN && i.isSink()) return true;
        }
        return false;
    }

    private void unregisterV02Receivers() {
        if (screenReceiver != null) {
            try { unregisterReceiver(screenReceiver); } catch (Throwable ignored) {}
            screenReceiver = null;
        }
        if (audioDevices != null) {
            AudioManager am = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
            if (am != null) am.unregisterAudioDeviceCallback(audioDevices);
            audioDevices = null;
        }
    }

    /** v0.2 screen locked bug: announce lock and unlock, and drop the stale navigator. */
    private void onScreenEvent(String action) {
        if (action == null) return;
        switch (action) {
            case Intent.ACTION_SCREEN_OFF:
                try { pyThread.execute(NvdaPy::saveConfig); } catch (Throwable ignored) { }
                stopSayAll();
                if (speech != null) speech.cancel();
                navigator = null;
                lastContainers = new ArrayList<>();
                if (Prefs.lockAnnounce(this)) speak(getString(R.string.screen_off), true);
                break;
            case Intent.ACTION_SCREEN_ON:
                navigator = null;
                if (Prefs.lockAnnounce(this) && isLocked()) speak(getString(R.string.screen_locked), true);
                main.removeCallbacks(windowChanged);
                main.postDelayed(windowChanged, 600);
                break;
            case Intent.ACTION_USER_PRESENT:
                navigator = null;
                if (Prefs.lockAnnounce(this)) speak(getString(R.string.screen_unlocked), true);
                main.removeCallbacks(windowChanged);
                main.postDelayed(windowChanged, 600);
                break;
            case Intent.ACTION_POWER_CONNECTED:
                lastPowerPlugged = Boolean.TRUE;
                lastPowerEventAt = SystemClock.uptimeMillis();
                if (Prefs.connectionSounds(this)) Sounds.play("connected");
                announcePowerState(true);
                break;
            case Intent.ACTION_POWER_DISCONNECTED:
                lastPowerPlugged = Boolean.FALSE;
                lastPowerEventAt = SystemClock.uptimeMillis();
                if (Prefs.connectionSounds(this)) Sounds.play("disconnected");
                announcePowerState(false);
                break;
            case Intent.ACTION_BATTERY_LOW:
                if (Prefs.powerAnnounce(this)) {
                    int pct = currentBatteryPercent();
                    String msg = pct >= 0
                            ? (getString(R.string.battery_low) + ", " + String.format(m("percentFmt", "%d percent"), pct))
                            : getString(R.string.battery_low);
                    speak(msg, false);
                }
                break;
            default: break;
        }
    }

    private void reportAddonFailures(JSONArray failed) {
        if (failed == null) return;
        for (int i = 0; i < failed.length(); i++) {
            org.json.JSONObject o = failed.optJSONObject(i);
            if (o != null) reportAddonFailure(o.optString("summary"), o.optString("reason"));
        }
    }

    private void reportAddonFailure(String summary, String reason) {
        Sounds.play("error");
        speak(getString(R.string.addon_turned_off, summary, reason == null ? "" : reason), false);
    }

    /** Reloads add-ons after changes in the Add-on Store (NVDA restarts itself for this). */
    static void restartAddons() {
        NvidiatorService s = instance;
        if (s == null) return;
        if (NvdaPy.frozen()) return;
        s.restartNvda();
    }

    private AccessibilityNodeInfo focusedEditable() {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) return null;
        AccessibilityNodeInfo f = root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        return f != null && f.isEditable() ? f : null;
    }

    /** Swipe left then right: clears the edit box; elsewhere reports the current item as before. */
    private void clearEdit() {
        AccessibilityNodeInfo e = focusedEditable();
        if (e == null) { run("current"); return; }
        e = Nodes.live(e);
        if (e == null) { Sounds.play("error"); return; }
        Bundle b = new Bundle();
        b.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, "");
        if (e.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, b)) speak(getString(R.string.cleared), true);
        else Sounds.play("error");
    }

    /** Swipe right then left: pastes in an edit box; elsewhere moves to the focus as before. */
    private void pasteCmd() {
        AccessibilityNodeInfo e = focusedEditable();
        if (e == null) { run("focus"); return; }
        ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
        if (cm == null || !cm.hasPrimaryClip()) { speak(getString(R.string.nothing_to_paste), true); return; }
        e = Nodes.live(e);
        if (e == null) { Sounds.play("error"); return; }
        if (e.performAction(AccessibilityNodeInfo.ACTION_PASTE)) {
            if (Prefs.clipboardSounds(this)) Sounds.play("paste");
            else speak(getString(R.string.pasted), true);
        } else Sounds.play("error");
    }

    private void clipAction(int action, int msg, String sound) {
        AccessibilityNodeInfo e = focusedEditable();
        if (e == null) e = navigator;
        e = Nodes.live(e);
        if (e != null && e.performAction(action)) {
            if (sound != null && Prefs.clipboardSounds(this)) Sounds.play(sound);
            else speak(getString(msg), true);
        } else Sounds.play("error");
    }

    private void selectAll() {
        AccessibilityNodeInfo e = focusedEditable();
        if (e == null) { Sounds.play("error"); return; }
        CharSequence t = e.getText();
        Bundle b = new Bundle();
        b.putInt(AccessibilityNodeInfo.ACTION_ARGUMENT_SELECTION_START_INT, 0);
        b.putInt(AccessibilityNodeInfo.ACTION_ARGUMENT_SELECTION_END_INT, t == null ? 0 : t.length());
        if (e.performAction(AccessibilityNodeInfo.ACTION_SET_SELECTION, b)) speak(getString(R.string.selected_all), true);
        else Sounds.play("error");
    }

    /** Jumps to the very first item of the page (its top), so links at the top of a long
     *  page are always reachable, whatever the focus was reading when the page opened. */
    private void goTop() {
        AccessibilityNodeInfo r = navRoot();
        List<AccessibilityNodeInfo> st = r == null ? new ArrayList<>() : Nodes.stops(r);
        if (st.isEmpty()) { speak(getString(R.string.cannot_scroll), true); return; }
        // Android's own focus has to move too: a double tap presses the item that has it.
        setNavigator(st.get(0), false, true);
        announce(navigator, true, "top");
    }

    private void goBottom() {
        AccessibilityNodeInfo r = navRoot();
        List<AccessibilityNodeInfo> st = r == null ? new ArrayList<>() : Nodes.stops(r);
        if (st.isEmpty()) { speak(getString(R.string.cannot_scroll), true); return; }
        setNavigator(st.get(st.size() - 1), false, true);
        announce(navigator, true, "bottom");
    }

    private void scrollCmd(int dir) {
        AccessibilityNodeInfo n = navigator;
        if (n == null) {
            AccessibilityNodeInfo r = navRoot();
            List<AccessibilityNodeInfo> st = r == null ? new ArrayList<>() : Nodes.stops(r);
            n = st.isEmpty() ? null : st.get(0);
        }
        boolean ok = n != null && scrollContaining(n, dir);
        if (!ok) {
            // A web page scrolls from the page root even when the focus is nowhere
            // scrollable: try the window's own scrollable node next.
            AccessibilityNodeInfo r = navRoot();
            if (r != null) {
                if (r.isScrollable()) ok = scrollNode(r, dir);
                if (!ok) ok = scrollContaining(r, dir);
                if (!ok) {
                    AccessibilityNodeInfo sc = findScrollableDescendant(r, 0);
                    if (sc != null) ok = scrollNode(sc, dir);
                }
            }
        }
        if (!ok) speak(getString(R.string.cannot_scroll), true);
    }

    private boolean scrollNode(AccessibilityNodeInfo n, int dir) {
        try {
            if (n.performAction(dir > 0
                    ? AccessibilityNodeInfo.ACTION_SCROLL_FORWARD
                    : AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD)) {
                return true;
            }
            int alt = dir > 0
                    ? AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_DOWN.getId()
                    : AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_UP.getId();
            return n.performAction(alt);
        } catch (Throwable t) {
            return false;
        }
    }

    private AccessibilityNodeInfo findScrollableDescendant(AccessibilityNodeInfo n, int depth) {
        if (n == null || depth > 14) return null;
        if (n.isScrollable() && n.isVisibleToUser()) return n;
        int count = Math.min(n.getChildCount(), 40);
        for (int i = 0; i < count; i++) {
            AccessibilityNodeInfo found = findScrollableDescendant(n.getChild(i), depth + 1);
            if (found != null) return found;
        }
        return null;
    }

    private void toggle(String key, boolean def, int on, int off) {
        boolean v = !Prefs.b(this, key, def);
        Prefs.get(this).edit().putBoolean(key, v).apply();
        speak(getString(v ? on : off), true);
    }

    void openActivity(Class<?> cls) {
        Intent i = new Intent(this, cls);
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        try { startActivity(i); } catch (Throwable t) { Log.w(TAG, "open " + cls.getSimpleName(), t); Sounds.play("error"); }
    }

    private static AccessibilityNodeInfo scrollableAncestor(AccessibilityNodeInfo n) {
        AccessibilityNodeInfo p = n == null ? null : n.getParent();
        for (int i = 0; i < 20 && p != null; i++) {
            if (p.isScrollable()) return p;
            p = p.getParent();
        }
        return null;
    }

    private static boolean isInside(AccessibilityNodeInfo n, AccessibilityNodeInfo ancestor) {
        AccessibilityNodeInfo p = n;
        for (int i = 0; i < 30 && p != null; i++) {
            if (p.equals(ancestor)) return true;
            p = p.getParent();
        }
        return false;
    }

    private static String signature(AccessibilityNodeInfo n) {
        return Nodes.simpleClass(n) + "|" + Nodes.name(n);
    }

    /** v0.2 automatic scrolling: the list's own items, in reading order. */
    private List<AccessibilityNodeInfo> itemsIn(AccessibilityNodeInfo list) {
        List<AccessibilityNodeInfo> out = new ArrayList<>();
        AccessibilityNodeInfo r = navRoot();
        if (r == null || list == null) return out;
        for (AccessibilityNodeInfo s : Nodes.stops(r)) if (isInside(s, list)) out.add(s);
        return out;
    }

    /**
     * v0.2 automatic scrolling. Returns true when it scrolled and will move the navigator itself:
     * swiping past the last visible item of a list scrolls the list and moves to the first new item.
     */
    private boolean autoScroll(List<AccessibilityNodeInfo> stops, int idx, int next, int dir) {
        if (idx < 0) return false;
        AccessibilityNodeInfo cur = stops.get(idx);
        AccessibilityNodeInfo list = scrollableAncestor(cur);
        // scrollPage has done this for a page.
        if (list == null || Nodes.isWeb(list)) return false;
        boolean can = Nodes.hasAction(list, dir > 0 ? AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_FORWARD
                : AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_BACKWARD);
        boolean nextInside = next >= 0 && next < stops.size() && isInside(stops.get(next), list);
        if (nextInside) return false; // Never scroll past a visible item (e.g. Add-on Store Install button)!
        if (!FlowLogic.shouldAutoScroll(Prefs.autoScroll(this), true, can, nextInside)) return false;
        List<AccessibilityNodeInfo> beforeNodes = itemsIn(list);
        List<String> before = new ArrayList<>();
        for (AccessibilityNodeInfo b : beforeNodes) before.add(signature(b));
        int navIndex = beforeNodes.indexOf(cur);
        if (SystemClock.uptimeMillis() < scrollBusyUntil) return true;   // a scroll is still settling
        lastScrollAt = SystemClock.uptimeMillis();
        scrollBusyUntil = lastScrollAt + 150;
        Nodes.invalidateStops();
        if (!list.refresh() || !list.isVisibleToUser()) return false;
        if (!list.performAction(dir > 0 ? AccessibilityNodeInfo.ACTION_SCROLL_FORWARD : AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD)) return false;
        main.postDelayed(() -> {
            Nodes.invalidateStops();
            list.refresh();
            List<AccessibilityNodeInfo> afterNodes = itemsIn(list);
            List<String> after = new ArrayList<>();
            for (AccessibilityNodeInfo a : afterNodes) after.add(signature(a));
            int pick = FlowLogic.pickAfterScroll(before, after, navIndex, dir);
            if (pick >= 0 && pick < afterNodes.size()) {
                setNavigator(afterNodes.get(pick), true, true);
            } else if (!afterNodes.isEmpty() && !after.equals(before)) {
                // Stay inside the scrolled container instead of jumping back to the window title!
                setNavigator(afterNodes.get(dir > 0 ? 0 : afterNodes.size() - 1), true, true);
            } else {
                moveInFlow(dir, false);
            }
        }, 110);
        return true;
    }

    public void pyPlayFile(String path) { main.post(() -> Sounds.playFile(path)); }

    /** A wave with stereo volumes, for add-ons' spatial audio (audio themes). */
    public void pyPlayFileStereo(String path, int left, int right) {
        main.post(() -> Sounds.playFileStereo(path, left, right));
    }

    /** The screen size for add-ons that lay out overlays: {width, height} as JSON. */
    public int[] pyScreenSize() {
        android.util.DisplayMetrics m = getResources().getDisplayMetrics();
        return new int[]{m.widthPixels, m.heightPixels};
    }

    /** The phone's battery for monitoring add-ons: {"percent", "plugged", "status",
     *  "chargeCounterUah", "currentNowUa", "temperature"} as JSON. chargeCounter and
     *  currentNow feed time-remaining estimates; temperature comes from the sticky
     *  ACTION_BATTERY_CHANGED broadcast when the device reports it. */
    private volatile Boolean lastPowerPlugged = null;
    private volatile long lastPowerEventAt = 0L;

    private int currentBatteryPercent() {
        try {
            Intent b = registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            if (b != null) {
                int level = b.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
                int scale = b.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
                if (level >= 0 && scale > 0) return Math.round(level * 100f / scale);
            }
            android.os.BatteryManager bm = (android.os.BatteryManager) getSystemService(BATTERY_SERVICE);
            if (bm != null) {
                int cap = bm.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY);
                if (cap >= 0 && cap <= 100) return cap;
            }
        } catch (Throwable ignored) {}
        return -1;
    }

    private void announcePowerState(boolean connected) {
        int pct = currentBatteryPercent();
        if (Prefs.powerAnnounce(this)) {
            String state = connected ? m("plugged", "Plugged in") : m("unplugged", "Unplugged");
            String msg = pct >= 0
                    ? (state + ", " + String.format(m("percentFmt", "%d percent"), pct))
                    : state;
            speak(msg, false);
        }
        if (Addons.started() && !NvdaPy.frozen() && !coreMode) {
            final boolean isPlugged = connected;
            final int level = pct;
            pyThread.execute(() -> {
                try { NvdaPy.module("addonHandler").callAttr("onPowerChanged", isPlugged, level); }
                catch (Throwable ignored) {}
            });
        }
    }

    public String pyBattery() {
        try {
            android.os.BatteryManager bm = (android.os.BatteryManager) getSystemService(BATTERY_SERVICE);
            int percent = bm == null ? -1 : bm.getIntProperty(android.os.BatteryManager.BATTERY_PROPERTY_CAPACITY);
            int status = bm == null ? 0 : bm.getIntProperty(android.os.BatteryManager.BATTERY_PROPERTY_STATUS);
            long chargeCounter = bm == null ? 0 : bm.getLongProperty(android.os.BatteryManager.BATTERY_PROPERTY_CHARGE_COUNTER);
            int currentNow = bm == null ? 0 : bm.getIntProperty(android.os.BatteryManager.BATTERY_PROPERTY_CURRENT_NOW);
            boolean charging = bm != null && bm.isCharging();
            Intent b = registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            int temp = 0, health = 0, voltage = 0, extraPlugged = 0;
            if (b != null) {
                int level = b.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
                int scale = b.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
                if ((percent < 0 || percent > 100) && level >= 0 && scale > 0) {
                    percent = Math.round(level * 100f / scale);
                }
                int intentStatus = b.getIntExtra(BatteryManager.EXTRA_STATUS, -1);
                if (intentStatus > 0 && (status <= 1 || status == Integer.MIN_VALUE)) {
                    status = intentStatus;
                }
                extraPlugged = b.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0);
                temp = b.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, 0);
                health = b.getIntExtra(BatteryManager.EXTRA_HEALTH, 0);
                voltage = b.getIntExtra(BatteryManager.EXTRA_VOLTAGE, 0);
            }
            if (percent < 0 || percent > 100) percent = 0;
            boolean plugged = (extraPlugged != 0) || charging
                    || status == android.os.BatteryManager.BATTERY_STATUS_CHARGING
                    || status == android.os.BatteryManager.BATTERY_STATUS_FULL;
            // Right after ACTION_POWER_CONNECTED / DISCONNECTED, the sticky intent can lag by a second.
            if (lastPowerPlugged != null && (SystemClock.uptimeMillis() - lastPowerEventAt) < 4000L) {
                plugged = lastPowerPlugged;
                if (plugged && status != android.os.BatteryManager.BATTERY_STATUS_FULL) {
                    status = android.os.BatteryManager.BATTERY_STATUS_CHARGING;
                    charging = true;
                } else if (!plugged) {
                    status = android.os.BatteryManager.BATTERY_STATUS_DISCHARGING;
                    charging = false;
                }
            }
            String pluggedType = "none";
            if ((extraPlugged & BatteryManager.BATTERY_PLUGGED_AC) != 0) pluggedType = "ac";
            else if ((extraPlugged & BatteryManager.BATTERY_PLUGGED_USB) != 0) pluggedType = "usb";
            else if ((extraPlugged & BatteryManager.BATTERY_PLUGGED_WIRELESS) != 0) pluggedType = "wireless";
            else if (plugged) pluggedType = "ac";

            org.json.JSONObject o = new org.json.JSONObject();
            o.put("percent", percent);
            o.put("plugged", plugged);
            o.put("charging", charging || status == android.os.BatteryManager.BATTERY_STATUS_CHARGING);
            o.put("pluggedType", pluggedType);
            o.put("status", status);
            o.put("chargeCounterUah", chargeCounter);
            o.put("currentNowUa", currentNow);
            o.put("temperature", temp);
            o.put("health", health);
            o.put("voltageUv", voltage);
            return o.toString();
        } catch (Throwable t) {
            Log.w(TAG, "pyBattery", t);
            return "{}";
        }
    }

    /** A PNG of the screen for OCR add-ons. Android 11 and newer only; "" otherwise. */
    public String pyTakeScreenshot() {
        try {
            if (Build.VERSION.SDK_INT < 30) {
                main.post(() -> speakDirect(getString(R.string.screenshot_unavailable), true));
                return "";
            }
            final java.util.concurrent.CountDownLatch latch = new java.util.concurrent.CountDownLatch(1);
            final String[] out = new String[]{""};
            takeScreenshot(0, main::post, new android.accessibilityservice.AccessibilityService.TakeScreenshotCallback() {
                @Override
                public void onSuccess(android.accessibilityservice.AccessibilityService.ScreenshotResult result) {
                    try {
                        android.graphics.Bitmap bmp = android.graphics.Bitmap.wrapHardwareBuffer(result.getHardwareBuffer(), result.getColorSpace());
                        if (bmp != null) {
                            java.io.File dir = new java.io.File(getCacheDir(), "screenshots");
                            dir.mkdirs();
                            java.io.File f = new java.io.File(dir, "screen" + System.currentTimeMillis() + ".png");
                            try (java.io.FileOutputStream fo = new java.io.FileOutputStream(f)) {
                                bmp.compress(android.graphics.Bitmap.CompressFormat.PNG, 100, fo);
                            }
                            out[0] = f.getAbsolutePath();
                            bmp.recycle();
                        }
                    } catch (Throwable t) {
                        Log.w(TAG, "screenshot save", t);
                    } finally {
                        latch.countDown();
                    }
                }

                @Override
                public void onFailure(int errorCode) {
                    Log.w(TAG, "screenshot failed: " + errorCode);
                    latch.countDown();
                }
            });
            latch.await(5, java.util.concurrent.TimeUnit.SECONDS);
            if (out[0].isEmpty()) main.post(() -> speakDirect(getString(R.string.screenshot_unavailable), true));
            return out[0];
        } catch (Throwable t) {
            Log.w(TAG, "pyTakeScreenshot", t);
            return "";
        }
    }

    /** Everything visible on screen as text: OCR add-ons read this instead of Windows OCR. */
    public String pyScreenText() {
        try {
            AccessibilityNodeInfo root = getRootInActiveWindow();
            StringBuilder sb = new StringBuilder();
            collectScreenText(root, sb, new int[]{0});
            return sb.toString();
        } catch (Throwable t) {
            Log.w(TAG, "pyScreenText", t);
            return "";
        }
    }

    private void collectScreenText(AccessibilityNodeInfo n, StringBuilder sb, int[] count) {
        if (n == null || count[0] > 400) return;
        count[0]++;
        try {
            CharSequence t = n.getText();
            if (t != null && t.length() > 0) sb.append(t).append('\n');
            CharSequence d = n.getContentDescription();
            if (d != null && d.length() > 0) sb.append(d).append('\n');
        } catch (Throwable ignored) {
        }
        for (int i = 0; i < n.getChildCount(); i++) collectScreenText(n.getChild(i), sb, count);
    }

    /** wx.FileDialog: opens Android's file picker; the path comes back to the bridge with
     *  the dialog's token, and the waiting add-on continues. */
    public void pyOpenUrl(String url) {
        main.post(() -> {
            try {
                Intent i = new Intent(Intent.ACTION_VIEW, Uri.parse(url));
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(i);
            } catch (Throwable t) {
                Log.w(TAG, "open url", t);
            }
        });
    }

    public void pyOpenPath(String path) {
        main.post(() -> {
            try {
                // A folder inside the user storage: the DocumentsUI document form opens the
                // Files app right there; a file goes through ACTION_VIEW like any doc.
                java.io.File f = new java.io.File(path);
                String rel = f.getAbsolutePath();
                String storage = android.os.Environment.getExternalStorageDirectory() != null
                        ? android.os.Environment.getExternalStorageDirectory().getAbsolutePath() : "";
                if (storage != null && rel.startsWith(storage)) {
                    rel = rel.substring(storage.length());
                    if (rel.startsWith("/")) rel = rel.substring(1);
                }
                android.net.Uri uri = android.provider.DocumentsContract.buildDocumentUri(
                        "com.android.externalstorage.documents", "primary:" + rel);
                Intent i = new Intent(Intent.ACTION_VIEW);
                i.setDataAndType(uri, f.isDirectory() ? "resource/folder" : "application/octet-stream");
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(i);
            } catch (Throwable t) {
                try {
                    speakDirect("Could not open the folder in the Files app. " + path, false);
                } catch (Throwable ignored) {
                }
            }
        });
    }

    public void pyPickFile(String token, String title) {
        main.post(() -> {
            try {
                Intent i = new Intent(this, FilePickerActivity.class);
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                i.putExtra("token", token == null ? "" : token);
                if (title != null && !title.isEmpty()) i.putExtra("title", title);
                startActivity(i);
            } catch (Throwable t) {
                Log.w(TAG, "pyPickFile", t);
                NvdaPy.filePicked(token, "");
            }
        });
    }

    // ------------------------------------------------------------------ gestures

    @Override
    public boolean onGesture(AccessibilityGestureEvent event) {
        if (Build.VERSION.SDK_INT >= 30) return handleGesture(event.getGestureId());
        return false;
    }

    private final RestartGesture restartGesture = new RestartGesture();

    @Override
    protected boolean onGesture(int gestureId) {
        // Android 10 and older deliver gestures here; 11 and newer deliver the event above.
        // Both end in handleGesture, so the four-swipe restart works on either.
        return handleGesture(gestureId);
    }

    private boolean handleGesture(int id) {
        String key = gestureKey(id);
        return key != null && handleGesture(key);
    }

    private boolean handleGesture(String key) {
        // Four swipes up within three seconds hard reboot the Python core. This used to live in
        // onGesture(int), which Android 11 and newer never call, so on those versions the swipe
        // did nothing while 4fingerSwipeUp was also bound to "top".
        if ("4fingerSwipeUp".equals(key) && restartGesture.swipe(SystemClock.uptimeMillis())) {
            Sounds.play("exit");
            speakDirect("Hard rebooting Nvidiator", true);
            main.postDelayed(() -> {
                try { restartNvda(); } catch (Throwable ignored) { }
            }, 350);
            return true;
        }
        if (sayAllActive && !"swipeDownRight".equals(key)) stopSayAll();
        // Add-on scripts bound to this gesture run first, like NVDA's global plugins.
        Addons.GestureResult ar = Addons.gesture(Addons.tsIdentifier(key), GestureMap.gestureName(key));
        if (ar.failedAddon != null) reportAddonFailure(ar.failedAddon, ar.reason);
        if (ar.handled) return true;
        // A slider focused in a form: one-finger swipe up/down adjusts it (NVDA desktop
        // behaviour), instead of navigating away from the slider.
        if (("swipeUp".equals(key) || "swipeDown".equals(key)) && WxFormActivity.adjustSlider(key)) return true;
        // A slider of any other app: swipe up raises it, swipe down lowers it (2.2).
        if (("swipeUp".equals(key) || "swipeDown".equals(key)) && adjustFocusedRange("swipeUp".equals(key))) return true;
        // TalkBack-style custom actions: swipe up/down cycles actions on the focused node.
        if (("swipeUp".equals(key) || "swipeDown".equals(key)) && cycleNodeAction("swipeDown".equals(key))) return true;
        // Gaming mode: everything but the menu gestures reaches the game as a plain touch.
        if (gameQuiet && !"swipeDownRight".equals(key) && !"3fingerTap".equals(key)
                && !"2fingerDoubleTap".equals(key)) {
            passthrough(key);
            return true;
        }
        GestureMap.apiLevel = Build.VERSION.SDK_INT;
        if (gestureOverrides == null) gestureOverrides = GestureMap.parse(Prefs.s(this, Prefs.GESTURE_MAP, ""));
        String cmd = GestureMap.resolve(key, gestureOverrides);
        // Safety: if the saved bindings somehow leave no NVDA menu gesture, the TalkBack menu gesture opens it.
        if (cmd == null && "swipeDownRight".equals(key) && GestureMap.leavesNoMenu(gestureOverrides)) cmd = "menu";
        if (cmd == null) return false;
        run(cmd);
        return true;
    }


    private static String gestureKey(int id) {
        switch (id) {
            case GESTURE_SWIPE_RIGHT: return "swipeRight";
            case GESTURE_SWIPE_LEFT: return "swipeLeft";
            case GESTURE_SWIPE_UP: return "swipeUp";
            case GESTURE_SWIPE_DOWN: return "swipeDown";
            case GESTURE_SWIPE_LEFT_AND_RIGHT: return "swipeLeftRight";
            case GESTURE_SWIPE_RIGHT_AND_LEFT: return "swipeRightLeft";
            case GESTURE_SWIPE_UP_AND_DOWN: return "swipeUpDown";
            case GESTURE_SWIPE_DOWN_AND_UP: return "swipeDownUp";
            case GESTURE_SWIPE_DOWN_AND_RIGHT: return "swipeDownRight";
            case GESTURE_SWIPE_DOWN_AND_LEFT: return "swipeDownLeft";
            case GESTURE_SWIPE_UP_AND_LEFT: return "swipeUpLeft";
            case GESTURE_SWIPE_UP_AND_RIGHT: return "swipeUpRight";
            case GESTURE_SWIPE_LEFT_AND_UP: return "swipeLeftUp";
            case GESTURE_SWIPE_LEFT_AND_DOWN: return "swipeLeftDown";
            case GESTURE_SWIPE_RIGHT_AND_UP: return "swipeRightUp";
            case GESTURE_SWIPE_RIGHT_AND_DOWN: return "swipeRightDown";
            default: break;
        }
        if (Build.VERSION.SDK_INT >= 30) {
            switch (id) {
                case GESTURE_2_FINGER_SINGLE_TAP: return "2fingerTap";
                case GESTURE_2_FINGER_DOUBLE_TAP: return "2fingerDoubleTap";
                case GESTURE_2_FINGER_TRIPLE_TAP: return "2fingerTripleTap";
                case GESTURE_3_FINGER_SINGLE_TAP: return "3fingerTap";
                case GESTURE_3_FINGER_DOUBLE_TAP: return "3fingerDoubleTap";
                case GESTURE_3_FINGER_TRIPLE_TAP: return "3fingerTripleTap";
                case GESTURE_3_FINGER_SWIPE_UP: return "3fingerSwipeUp";
                case GESTURE_3_FINGER_SWIPE_DOWN: return "3fingerSwipeDown";
                case GESTURE_3_FINGER_SWIPE_LEFT: return "3fingerSwipeLeft";
                case GESTURE_3_FINGER_SWIPE_RIGHT: return "3fingerSwipeRight";
                case GESTURE_4_FINGER_SINGLE_TAP: return "4fingerTap";
                case GESTURE_4_FINGER_DOUBLE_TAP: return "4fingerDoubleTap";
                case GESTURE_4_FINGER_TRIPLE_TAP: return "4fingerTripleTap";
                case GESTURE_4_FINGER_SWIPE_UP: return "4fingerSwipeUp";
                case GESTURE_4_FINGER_SWIPE_DOWN: return "4fingerSwipeDown";
                case GESTURE_4_FINGER_SWIPE_LEFT: return "4fingerSwipeLeft";
                case GESTURE_4_FINGER_SWIPE_RIGHT: return "4fingerSwipeRight";
                default: break;
            }
        }
        if (Build.VERSION.SDK_INT >= 31) {
            switch (id) {
                case GESTURE_2_FINGER_DOUBLE_TAP_AND_HOLD: return "2fingerDoubleTapHold";
                case GESTURE_3_FINGER_DOUBLE_TAP_AND_HOLD: return "3fingerDoubleTapHold";
                default: break;
            }
        }
        return null;
    }

    // ------------------------------------------------------------------ keyboard

    private boolean isNvdaKey(int code) {
        return (code == KeyEvent.KEYCODE_INSERT && Prefs.keyInsert(this))
                || (code == KeyEvent.KEYCODE_CAPS_LOCK && Prefs.keyCapsLock(this))
                || (code == KeyEvent.KEYCODE_NUMPAD_0 && Prefs.keyInsert(this));
    }

    @Override
    protected boolean onKeyEvent(KeyEvent event) {
        try {
            return handleKey(event);
        } catch (Throwable t) {
            Log.e(TAG, "key", t);
            return false;
        }
    }

    private boolean handleKey(KeyEvent ev) {
        int code = ev.getKeyCode();
        boolean down = ev.getAction() == KeyEvent.ACTION_DOWN;
        if (down) pageScrollGen++;
        // Volume keys: a finger held on the screen turns them into NVDA's own volume knob
        // (the keys are consumed); otherwise the phone changes its volume as usual and NVDA
        // announces the new level. Both keys together stay free for the accessibility shortcut.
        if (code == KeyEvent.KEYCODE_VOLUME_UP || code == KeyEvent.KEYCODE_VOLUME_DOWN) {
            if (!down) return false;
            lastVolumeKeyTime = SystemClock.uptimeMillis();
            if (speech != null) speech.userChangedVolume();
            {
                AudioManager am = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
                int dir = code == KeyEvent.KEYCODE_VOLUME_UP ? AudioManager.ADJUST_RAISE : AudioManager.ADJUST_LOWER;
                if (streamFor() == AudioManager.STREAM_MUSIC && !fingerDown) {
                    main.postDelayed(this::announceVolume, 350);
                    return false;   // system handles media volume normally
                }
                am.adjustStreamVolume(streamFor(), dir, AudioManager.FLAG_SHOW_UI);
                announceVolume();
                return true;
            }
        }
        if (false) {
            main.postDelayed(this::announceVolume, 350);
            return false;
        }
        if (code == KeyEvent.KEYCODE_POWER) return false;
        // Deliberate emergency recovery shortcut (Ctrl+Alt+Shift+Backspace): impossible to trigger accidentally.
        if (down && ev.getRepeatCount() == 0 && code == KeyEvent.KEYCODE_DEL
                && ev.isCtrlPressed() && ev.isAltPressed() && ev.isShiftPressed()) {
            Sounds.play("exit");
            speakDirect("Emergency recovery triggered. Opening Recovery.", true);
            main.post(() -> openActivity(RecoveryActivity.class));
            return true;
        }
        // 2.5 "Speak command keys": a key pressed with Control, Alt or Windows is spoken, as in NVDA.
        if (down && ev.getRepeatCount() == 0 && Prefs.speakCommandKeys(this) && !isNvdaKey(code)
                && (ev.isCtrlPressed() || ev.isAltPressed() || ev.isMetaPressed())
                && !KeyEvent.isModifierKey(code)) {
            StringBuilder kn = new StringBuilder();
            if (ev.isCtrlPressed()) kn.append("control ");
            if (ev.isAltPressed()) kn.append("alt ");
            if (ev.isMetaPressed()) kn.append("windows ");
            if (ev.isShiftPressed()) kn.append("shift ");
            kn.append(nvdaKeyName(code));
            speak(kn.toString().replaceAll("([a-z])([A-Z])", "$1 $2").toLowerCase(java.util.Locale.ROOT), false);
        }
        // Track Caps Lock, Num Lock, Scroll Lock states for LockChime and keyboard add-ons.
        if (down && ev.getRepeatCount() == 0 && (code == KeyEvent.KEYCODE_CAPS_LOCK
                || code == KeyEvent.KEYCODE_NUM_LOCK || code == KeyEvent.KEYCODE_SCROLL_LOCK)) {
            boolean caps = (code == KeyEvent.KEYCODE_CAPS_LOCK) ? !ev.isCapsLockOn() : ev.isCapsLockOn();
            boolean num = (code == KeyEvent.KEYCODE_NUM_LOCK) ? !ev.isNumLockOn() : ev.isNumLockOn();
            boolean scroll = (code == KeyEvent.KEYCODE_SCROLL_LOCK) ? !ev.isScrollLockOn() : ev.isScrollLockOn();
            if (NvdaPy.ready()) {
                final boolean fc = caps, fn = num, fs = scroll;
                final String lockIdent = code == KeyEvent.KEYCODE_CAPS_LOCK ? "kb:capslock"
                        : code == KeyEvent.KEYCODE_NUM_LOCK ? "kb:numlock" : "kb:scrolllock";
                if (!isNvdaKey(code)) {
                    pyThread.execute(() -> {
                        NvdaPy.setLockState(fc, fn, fs);
                        if (Addons.started()) Addons.gesture(lockIdent, lockIdent.substring(3));
                    });
                    return false; // Let Android toggle the hardware lock key normally
                }
            }
        }
        if (isNvdaKey(code)) {
            if (down) {
                if (ev.getRepeatCount() == 0) { nvdaKeyDown = true; nvdaKeyUsed = false; }
            } else {
                boolean wasUnused = !nvdaKeyUsed;
                nvdaKeyDown = false;
                // If Caps Lock is set as NVDA key and tapped solo, still notify LockChime.
                if (wasUnused && code == KeyEvent.KEYCODE_CAPS_LOCK && NvdaPy.ready() && Addons.started()) {
                    final boolean fc = !ev.isCapsLockOn(), fn = ev.isNumLockOn(), fs = ev.isScrollLockOn();
                    pyThread.execute(() -> {
                        NvdaPy.setLockState(fc, fn, fs);
                        Addons.gesture("kb:capslock", "capslock");
                    });
                }
            }
            return true;
        }
        if ((code == KeyEvent.KEYCODE_CTRL_LEFT || code == KeyEvent.KEYCODE_CTRL_RIGHT) && down && !nvdaKeyDown) {
            // NVDA: pressing Control stops speech.
            stopSayAll();
            if (speech != null) speech.cancel();
            return false;
        }
        if (nvdaKeyDown && down && ev.getRepeatCount() == 0 && Addons.started() && !KeyEvent.isModifierKey(code)) {
            String keyName = nvdaKeyName(code);
            String ident = "kb:NVDA+" + (ev.isCtrlPressed() ? "control+" : "") + (ev.isShiftPressed() ? "shift+" : "")
                    + (ev.isAltPressed() ? "alt+" : "") + (ev.isMetaPressed() ? "windows+" : "") + keyName;
            Addons.GestureResult ar = Addons.gesture(ident, ident.substring(3));
            if (ar.failedAddon != null) { final String a = ar.failedAddon, r = ar.reason; main.post(() -> reportAddonFailure(a, r)); }
            if (ar.handled) { nvdaKeyUsed = true; return true; }
        }
        // Authentic NVDA inputCore.manager._captureFunc single-key capture (e.g. AI Voice Dictation command mode).
        if (!nvdaKeyDown && down && ev.getRepeatCount() == 0 && Addons.started()
                && !KeyEvent.isModifierKey(code) && NvdaPy.hasCaptureFunc()) {
            String keyName = nvdaKeyName(code);
            String ident = "kb:" + (ev.isCtrlPressed() ? "control+" : "") + (ev.isShiftPressed() ? "shift+" : "")
                    + (ev.isAltPressed() ? "alt+" : "") + (ev.isMetaPressed() ? "windows+" : "") + keyName;
            if (NvdaPy.dispatchCapturedKey(ident, keyName)) return true;
        }
        if (!nvdaKeyDown && down && ev.getRepeatCount() == 0 && Addons.started()
                && (ev.isCtrlPressed() || ev.isAltPressed() || ev.isMetaPressed())
                && !KeyEvent.isModifierKey(code)) {
            String keyName = nvdaKeyName(code);
            String ident = "kb:" + (ev.isCtrlPressed() ? "control+" : "") + (ev.isShiftPressed() ? "shift+" : "")
                    + (ev.isAltPressed() ? "alt+" : "") + (ev.isMetaPressed() ? "windows+" : "") + keyName;
            Addons.GestureResult ar = Addons.gesture(ident, ident.substring(3));
            if (ar.failedAddon != null) { final String a = ar.failedAddon, r = ar.reason; main.post(() -> reportAddonFailure(a, r)); }
            if (ar.handled) return true;
        }
        if (nvdaKeyDown) {
            // NVDA's layout supplies the default; the user's own changes, from Input gestures,
            // are applied on top. A key the user unbound resolves to null and falls through to
            // the app, which is what "unbound" has to mean.
            String id = keyGestureId(code, ev.isShiftPressed(), ev.isCtrlPressed());
            String cmd = KeyMap.resolve(id, nvdaKeyCommand(code, ev.isShiftPressed(), ev.isCtrlPressed()),
                    keyOverrides());
            if (cmd != null) {
                if (down && ev.getRepeatCount() == 0) {
                    nvdaKeyUsed = true;
                    final String c = cmd;
                    main.post(() -> run(c));
                }
                return true;
            }
            return false;
        }
        String browse = browseCommand(code);
        // Quick navigation off means the person does not want keys taken from the app they are in,
        // and that has to cover these four as well: they were read before the quickNav check below
        // and quietly ignored the setting.
        if (browse != null && Prefs.quickNav(this)
                && FlowLogic.browseKey(ev.isCtrlPressed() || ev.isAltPressed() || ev.isMetaPressed() || ev.isShiftPressed(),
                navigator != null && Nodes.isWeb(navigator), passThrough, isEditableFocused())) {
            if (down && ev.getRepeatCount() == 0) main.post(() -> run(browse));
            return true;
        }
        // NVDA's single letter navigation, when not typing in an edit field and not in focus mode.
        if (!passThrough && Prefs.quickNav(this) && !ev.isCtrlPressed() && !ev.isAltPressed() && !ev.isMetaPressed()
                && !isEditableFocused()) {
            String role = quickNavRole(code);
            if (role != null) {
                if (down && ev.getRepeatCount() == 0) {
                    final boolean back = ev.isShiftPressed();
                    main.post(() -> quickNav(role, back ? -1 : 1));
                }
                return true;
            }
        }
        return false;
    }

    private static String browseCommand(int code) {
        switch (code) {
            case KeyEvent.KEYCODE_ENTER: case KeyEvent.KEYCODE_NUMPAD_ENTER: case KeyEvent.KEYCODE_SPACE: return "activate";
            case KeyEvent.KEYCODE_DPAD_DOWN: return "next";
            case KeyEvent.KEYCODE_DPAD_UP: return "previous";
            default: return null;
        }
    }

    private boolean isEditableFocused() {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) return false;
        AccessibilityNodeInfo f = root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        return f != null && f.isEditable();
    }

    /** NVDA's desktop and laptop layout commands, with Insert or Caps Lock as the NVDA key. */
    /** NVDA's name of a key, as add-ons write it in "kb:NVDA+..." gestures. */
    static String nvdaKeyName(int code) {
        switch (code) {
            case KeyEvent.KEYCODE_DPAD_UP: return "upArrow";
            case KeyEvent.KEYCODE_DPAD_DOWN: return "downArrow";
            case KeyEvent.KEYCODE_DPAD_LEFT: return "leftArrow";
            case KeyEvent.KEYCODE_DPAD_RIGHT: return "rightArrow";
            case KeyEvent.KEYCODE_ENTER: return "enter";
            case KeyEvent.KEYCODE_NUMPAD_ENTER: return "numpadEnter";
            case KeyEvent.KEYCODE_NUMPAD_MULTIPLY: return "numpadMultiply";
            case KeyEvent.KEYCODE_COMMA: return "comma";
            case KeyEvent.KEYCODE_PERIOD: return "period";
            default:
                String n = KeyEvent.keyCodeToString(code).replace("KEYCODE_", "").toLowerCase(java.util.Locale.ROOT);
                return n.replace("numpad_", "numpad");
        }
    }

    private static java.util.Map<String, String> keyboardDefaults;

    /** The keys this build offers: every NVDA combination that runs a command. */
    private static int[] keyboardCodes() {
        int[] codes = new int[80];
        int n = 0;
        for (int c = KeyEvent.KEYCODE_A; c <= KeyEvent.KEYCODE_Z; c++) codes[n++] = c;
        for (int c = KeyEvent.KEYCODE_0; c <= KeyEvent.KEYCODE_9; c++) codes[n++] = c;
        int[] more = {KeyEvent.KEYCODE_DPAD_UP, KeyEvent.KEYCODE_DPAD_DOWN, KeyEvent.KEYCODE_DPAD_LEFT, KeyEvent.KEYCODE_DPAD_RIGHT,
            KeyEvent.KEYCODE_TAB, KeyEvent.KEYCODE_SPACE, KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_F1, KeyEvent.KEYCODE_F12,
            KeyEvent.KEYCODE_COMMA, KeyEvent.KEYCODE_PERIOD, KeyEvent.KEYCODE_NUMPAD_2, KeyEvent.KEYCODE_NUMPAD_4, KeyEvent.KEYCODE_NUMPAD_5,
            KeyEvent.KEYCODE_NUMPAD_6, KeyEvent.KEYCODE_NUMPAD_8, KeyEvent.KEYCODE_NUMPAD_ENTER, KeyEvent.KEYCODE_NUMPAD_MULTIPLY};
        for (int c : more) codes[n++] = c;
        return java.util.Arrays.copyOf(codes, n);
    }

    /** Our name for a key combination, the same shape add-ons use: "NVDA+control+z". */
    static String keyGestureId(int code, boolean shift, boolean ctrl) {
        return "NVDA+" + (ctrl ? "control+" : "") + (shift ? "shift+" : "") + nvdaKeyName(code);
    }

    /**
     * NVDA's own keyboard layout, as key gesture to command. Derived from nvdaKeyCommand, so the
     * table and the behaviour cannot drift apart, and handed to KeyMap which applies the user's
     * changes on top.
     */
    java.util.Map<String, String> keyboardDefaults() {
        if (keyboardDefaults == null) {
            java.util.Map<String, String> m = new java.util.LinkedHashMap<>();
            for (int c : keyboardCodes()) {
                for (int mod = 0; mod < 3; mod++) {
                    boolean shift = mod == 1, ctrl = mod == 2;
                    String cmd = nvdaKeyCommand(c, shift, ctrl);
                    if (cmd == null) continue;
                    String id = keyGestureId(c, shift, ctrl);
                    if (!m.containsKey(id)) m.put(id, cmd);
                }
            }
            keyboardDefaults = m;
        }
        return keyboardDefaults;
    }

    /** The keyboard command NVDA gives a command, after the user's changes, or null. */
    private String keyboardEquivalent(String cmd) {
        java.util.List<String> keys = KeyMap.keysRunning(cmd, keyboardDefaults(), keyOverrides());
        return keys.isEmpty() ? null : keys.get(0);
    }

    /** The user's keyboard changes, loaded on first use. */
    Map<String, String> keyOverrides() {
        if (keyOverrides == null) keyOverrides = KeyMap.parse(Prefs.s(this, Prefs.KEY_MAP, ""));
        return keyOverrides;
    }

    /** The keys Input gestures lists, with the command each runs now. */
    String keyboardGesturesJson() {
        org.json.JSONArray out = new org.json.JSONArray();
        java.util.Map<String, String> defs = keyboardDefaults();
        for (String id : KeyMap.keys(defs, keyOverrides())) {
            try {
                org.json.JSONObject o = new org.json.JSONObject();
                o.put("id", id);
                o.put("command", KeyMap.resolve(id, defs.get(id), keyOverrides()));
                o.put("isDefault", defs.containsKey(id));
                out.put(o);
            } catch (Throwable ignored) {
            }
        }
        return out.toString();
    }

    private String nvdaKeyCommand(int code, boolean shift, boolean ctrl) {
        if (ctrl) {
            switch (code) {
                case KeyEvent.KEYCODE_Z: return "console";
                case KeyEvent.KEYCODE_G: return "settings";
                case KeyEvent.KEYCODE_DPAD_RIGHT: return "ringNext";
                case KeyEvent.KEYCODE_DPAD_LEFT: return "ringPrevious";
                case KeyEvent.KEYCODE_DPAD_UP: return "ringUp";
                case KeyEvent.KEYCODE_DPAD_DOWN: return "ringDown";
                default: return null;
            }
        }
        if (shift) {
            switch (code) {
                case KeyEvent.KEYCODE_B: return "battery";
                case KeyEvent.KEYCODE_S: return "sleepMode";
                case KeyEvent.KEYCODE_COMMA: return "historyPrevious";
                case KeyEvent.KEYCODE_PERIOD: return "historyNext";
                case KeyEvent.KEYCODE_DPAD_RIGHT: return "objNext";
                case KeyEvent.KEYCODE_DPAD_LEFT: return "objPrevious";
                case KeyEvent.KEYCODE_DPAD_UP: return "objParent";
                case KeyEvent.KEYCODE_DPAD_DOWN: return "objChild";
                default: return null;
            }
        }
        switch (code) {
            case KeyEvent.KEYCODE_N: return "menu";
            case KeyEvent.KEYCODE_Q: return "quit";
            case KeyEvent.KEYCODE_S: return "speechMode";
            case KeyEvent.KEYCODE_T: return "title";
            case KeyEvent.KEYCODE_TAB: return "focus";
            case KeyEvent.KEYCODE_B: return "readWindow";
            case KeyEvent.KEYCODE_DPAD_DOWN: case KeyEvent.KEYCODE_A: return "sayAll";
            case KeyEvent.KEYCODE_DPAD_UP: case KeyEvent.KEYCODE_L: return "current";
            case KeyEvent.KEYCODE_F12: return "time";
            case KeyEvent.KEYCODE_C: return "clipboard";
            case KeyEvent.KEYCODE_P: return "symbolLevel";
            case KeyEvent.KEYCODE_1: return "inputHelp";
            case KeyEvent.KEYCODE_2: return "typedChars";
            case KeyEvent.KEYCODE_3: return "typedWords";
            case KeyEvent.KEYCODE_SPACE: return "passThrough";
            case KeyEvent.KEYCODE_ENTER: case KeyEvent.KEYCODE_NUMPAD_ENTER: return "activate";
            case KeyEvent.KEYCODE_NUMPAD_6: return "objNext";
            case KeyEvent.KEYCODE_NUMPAD_4: return "objPrevious";
            case KeyEvent.KEYCODE_NUMPAD_8: return "objParent";
            case KeyEvent.KEYCODE_NUMPAD_2: return "objChild";
            case KeyEvent.KEYCODE_NUMPAD_5: return "current";
            case KeyEvent.KEYCODE_NUMPAD_MULTIPLY: return "activate";
            case KeyEvent.KEYCODE_F1: return "speechViewer";
            default: return null;
        }
    }

    private static String quickNavRole(int code) {
        switch (code) {
            case KeyEvent.KEYCODE_H: return "heading";
            case KeyEvent.KEYCODE_K: return "link";
            case KeyEvent.KEYCODE_B: return "button";
            case KeyEvent.KEYCODE_E: return "edit";
            case KeyEvent.KEYCODE_X: return "checkbox";
            case KeyEvent.KEYCODE_C: return "combobox";
            case KeyEvent.KEYCODE_R: return "radio";
            case KeyEvent.KEYCODE_L: return "list";
            case KeyEvent.KEYCODE_I: return "listitem";
            case KeyEvent.KEYCODE_G: return "graphic";
            case KeyEvent.KEYCODE_D: return "landmark";
            case KeyEvent.KEYCODE_F: return "formfield";
            case KeyEvent.KEYCODE_T: return "table";
            default: return null;
        }
    }

    private boolean matchesQuickNav(String kind, String role, AccessibilityNodeInfo n) {
        switch (kind) {
            case "heading": return role.startsWith("HEADING");
            case "link": return role.equals("LINK");
            case "button": return role.equals("BUTTON") || role.equals("TOGGLEBUTTON");
            case "edit": return role.equals("EDITABLETEXT");
            case "checkbox": return role.equals("CHECKBOX") || role.equals("SWITCH");
            case "combobox": return role.equals("COMBOBOX");
            case "radio": return role.equals("RADIOBUTTON");
            case "listitem": return role.equals("LISTITEM");
            case "graphic": return role.equals("GRAPHIC");
            case "formfield": return n.isEditable() || n.isCheckable() || role.equals("COMBOBOX") || role.equals("SLIDER") || role.equals("BUTTON");
            default: return false;
        }
    }

    /** Turns the rotor dial and says where it landed. */
    private void cycleRotor(int dir) {
        String current = Prefs.rotor(this);
        String chosen = dir > 0 ? Rotor.next(current) : Rotor.previous(current);
        Prefs.put(this, Prefs.ROTOR, chosen);
        speakRaw(Rotor.name(chosen), true);
    }

    /** Moves by the rotor's kind when one is chosen and this is not a text field. False when the
     *  rotor does not apply, so next and previous keep moving by item as they always did. */
    private boolean rotorStep(int dir) {
        if (textMode) return false;
        String kind = Prefs.rotor(this);
        if (kind.isEmpty()) return false;
        quickNav(kind, dir);
        return true;
    }

    private void quickNav(String kind, int dir) {
        AccessibilityNodeInfo root = navRoot();
        if (root == null) return;
        List<AccessibilityNodeInfo> stops = Nodes.stops(root);
        int idx = navigator == null ? -1 : stops.indexOf(navigator);
        // In a page these keys stay in the page: the browser's own buttons come right after it.
        boolean web = navigator != null && Nodes.isWeb(navigator);
        if (quickNavFrom(stops, idx + dir, kind, dir, web)) return;
        // From the browser's own buttons they mean the page, wherever its items come in the list.
        if (!web) {
            int page = dir > 0 ? 0 : stops.size() - 1;
            while (page >= 0 && page < stops.size() && !Nodes.isWeb(stops.get(page))) page += dir;
            if (quickNavFrom(stops, page, kind, dir, true)) return;
        }
        quickNavFurther(stops, kind, dir);
    }

    /** Nothing on the screen: the browser looks through the rest of the page, scrolls there and moves
     *  accessibility focus, which the reader follows. */
    private void quickNavFurther(List<AccessibilityNodeInfo> stops, String kind, int dir) {
        AccessibilityNodeInfo before = navigator;
        AccessibilityNodeInfo edge = before != null && Nodes.isWeb(before) && before.refresh() ? before : pageEdge(stops, dir);
        String element = FlowLogic.htmlElement(kind);
        Bundle b = new Bundle();
        b.putString(AccessibilityNodeInfo.ACTION_ARGUMENT_HTML_ELEMENT_STRING, element);
        boolean found = edge != null && element != null && edge.performAction(dir > 0
                ? AccessibilityNodeInfo.ACTION_NEXT_HTML_ELEMENT : AccessibilityNodeInfo.ACTION_PREVIOUS_HTML_ELEMENT, b);
        if (!found) { quickNavNone(kind, dir); return; }
        int gen = ++pageScrollGen;
        main.postDelayed(() -> { if (gen == pageScrollGen && navigator == before) quickNavNone(kind, dir); }, 900);
    }

    private void quickNavNone(String kind, int dir) {
        speak(getString(dir > 0 ? R.string.no_next_fmt : R.string.no_previous_fmt, quickNavWords(kind)));
    }

    private boolean quickNavFrom(List<AccessibilityNodeInfo> stops, int from, String kind, int dir, boolean onlyWeb) {
        boolean containerKind = kind.equals("list") || kind.equals("landmark") || kind.equals("table");
        for (int i = from; i >= 0 && i < stops.size(); i += dir) {
            AccessibilityNodeInfo n = stops.get(i);
            if (onlyWeb && !Nodes.isWeb(n)) continue;
            boolean hit;
            if (containerKind) {
                List<AccessibilityNodeInfo> cs = Nodes.containers(n);
                hit = false;
                for (AccessibilityNodeInfo c : cs) {
                    if (lastContainers.contains(c)) continue;
                    String r = NvdaPy.ready() ? NvdaPy.roleInfo(Nodes.containerJson(c).toString()) : "";
                    if (r == null) r = "";
                    String cr = Nodes.chromeRoleNorm(c);
                    if (kind.equals("list") && (r.equals("LIST") || c.getCollectionInfo() != null)) hit = true;
                    if (kind.equals("table") && r.equals("TABLE")) hit = true;
                    if (kind.equals("landmark") && r.equals("LANDMARK")) hit = true;
                    if (kind.equals("landmark") && cr.equals("navigation")) hit = true;
                }
            } else {
                String role = NvdaPy.ready() ? NvdaPy.roleInfo(Nodes.toJson(n).toString()) : "";
                hit = role != null && matchesQuickNav(kind, role, n);
            }
            if (hit) {
                setNavigator(n, true, true);
                return true;
            }
        }
        return false;
    }

    private static String quickNavRoleName(String kind) {
        switch (kind) {
            case "heading": return "HEADING";
            case "link": return "LINK";
            case "button": return "BUTTON";
            case "edit": return "EDITABLETEXT";
            case "checkbox": return "CHECKBOX";
            case "combobox": return "COMBOBOX";
            case "radio": return "RADIOBUTTON";
            case "list": return "LIST";
            case "listitem": return "LISTITEM";
            case "graphic": return "GRAPHIC";
            case "landmark": return "LANDMARK";
            case "table": return "TABLE";
            default: return null;
        }
    }

    /** What the "no next X" message calls the thing it could not find. NVDA names each kind by its
     *  role, but a form field is not one of NVDA's roles, so it used to fall through to the role
     *  name "unknown" and the reader said "No next unknown". It has words of its own instead. */
    private String quickNavWords(String kind) {
        if ("formfield".equals(kind)) return getString(R.string.qn_form_field);
        String role = quickNavRoleName(kind);
        if (role == null) return kind;
        return NvdaPy.ready() ? NvdaPy.roleName(role) : kind;
    }

    // ------------------------------------------------------------------ menu, exit, TalkBack

    private void takeSnapshot() {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        snapFg = root;
        snapFocus = root == null ? null : root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if (snapFocus == null) snapFocus = navigator;
        snapNav = navigator;
    }

    void openMenu() {
        takeSnapshot();
        // Inside Nvidiator's own screens the menu opens as its own screen, as before. Over any
        // other app (home screen, other apps, the lock screen) the screen reader draws the same
        // Nvidiator menu itself, as an accessibility overlay. Android and phone makers (Xiaomi,
        // Oppo, Vivo...) can refuse to start a screen from the background, but cannot block this.
        if (menuOverlay != null) { menuShowPage(); return; }
        if (nvidiatorInFront()) {
            openActivity(NvdaMenuActivity.class);
            // If the screen still did not open, draw the same menu over the app instead.
            main.postDelayed(() -> { if (!NvdaMenuActivity.showing()) showOverlayMenu(); }, 900);
        } else {
            showOverlayMenu();
        }
    }

    private boolean nvidiatorInFront() {
        try {
            AccessibilityNodeInfo r = getRootInActiveWindow();
            return r != null && getPackageName().contentEquals(r.getPackageName() == null ? "" : r.getPackageName());
        } catch (Throwable t) {
            return false;
        }
    }

    // ---- the Nvidiator menu drawn over other apps --------------------------------------------

    private android.view.WindowManager menuWm;
    private android.widget.ScrollView menuOverlay;
    /** The pages of the overlay menu, deepest last: {section, title, rows}. */
    private final java.util.ArrayList<String[]> menuStack = new java.util.ArrayList<>();
    private int menuGen;

    boolean overlayMenuShowing() { return menuOverlay != null; }

    private final NvdaMenu.Host overlayHost = new NvdaMenu.Host() {
        @Override public Context ctx() { return NvidiatorService.this; }
        @Override public android.widget.LinearLayout page(String title) {
            return Ui.pageInto(NvidiatorService.this, menuOverlay, title);
        }
        @Override public void sub(String section, String title, String rows) {
            menuStack.add(new String[]{section, title, rows});
            menuShowPage();
        }
        @Override public void back() { overlayMenuBack(); }
        @Override public void closeAll() { dismissOverlayMenu(); }
        @Override public void openAndClose(Intent i) {
            dismissOverlayMenu();
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            try { startActivity(i); } catch (Throwable t) { Log.w(TAG, "menu open", t); Sounds.play("error"); }
        }
        @Override public boolean gone() { return menuOverlay == null; }
        @Override public void ui(Runnable r) { main.post(r); }
    };

    private void showOverlayMenu() {
        main.post(() -> {
            if (menuOverlay != null) return;
            try {
                android.widget.ScrollView scroll = new android.widget.ScrollView(this) {
                    @Override public boolean dispatchKeyEvent(android.view.KeyEvent e) {
                        int k = e.getKeyCode();
                        if (k == android.view.KeyEvent.KEYCODE_BACK || k == android.view.KeyEvent.KEYCODE_ESCAPE) {
                            if (e.getAction() == android.view.KeyEvent.ACTION_UP) overlayMenuBack();
                            return true;
                        }
                        return super.dispatchKeyEvent(e);
                    }
                };
                scroll.setFocusable(true);
                android.view.WindowManager.LayoutParams lp = new android.view.WindowManager.LayoutParams();
                lp.type = android.view.WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY;
                lp.format = android.graphics.PixelFormat.OPAQUE;
                lp.width = android.view.WindowManager.LayoutParams.MATCH_PARENT;
                lp.height = android.view.WindowManager.LayoutParams.MATCH_PARENT;
                lp.setTitle(getString(R.string.menu_title));
                menuWm = getSystemService(android.view.WindowManager.class);
                menuOverlay = scroll;
                menuStack.clear();
                menuStack.add(new String[]{"", null, null});
                menuWm.addView(scroll, lp);
                menuShowPage();
            } catch (Throwable t) {
                Log.w(TAG, "overlay menu", t);
                menuOverlay = null;
                menuStack.clear();
                Sounds.play("error");
            }
        });
    }

    /** Draws the deepest page of the overlay menu and puts the navigator on its first entry. */
    private void menuShowPage() {
        main.post(() -> {
            if (menuOverlay == null || menuStack.isEmpty()) return;
            String[] p = menuStack.get(menuStack.size() - 1);
            try {
                new NvdaMenu(overlayHost).build(p[0], p[1], p[2]);
            } catch (Throwable t) {
                Log.w(TAG, "overlay menu page", t);
            }
            final int gen = ++menuGen;
            main.postDelayed(() -> { if (gen == menuGen) focusOverlayMenu(p[1] != null ? p[1] : ""); }, 250);
        });
    }

    /** Moves the navigator into the overlay menu: its title, then the entries below it. */
    private void focusOverlayMenu(String unused) {
        if (menuOverlay == null) return;
        try {
            for (AccessibilityWindowInfo w : getWindows()) {
                if (w.getType() != AccessibilityWindowInfo.TYPE_ACCESSIBILITY_OVERLAY) continue;
                AccessibilityNodeInfo root = w.getRoot();
                if (root == null || !getPackageName().contentEquals(root.getPackageName() == null ? "" : root.getPackageName())) continue;
                List<AccessibilityNodeInfo> stops = Nodes.stops(root);
                if (stops.isEmpty()) continue;
                setNavigator(stops.get(0), true, true);
                return;
            }
        } catch (Throwable t) {
            Log.w(TAG, "overlay focus", t);
        }
    }

    /** Back, Escape or Cancel in the overlay menu: one page up, or close it from the top page. */
    void overlayMenuBack() {
        main.post(() -> {
            if (menuOverlay == null) return;
            if (menuStack.size() > 1) {
                menuStack.remove(menuStack.size() - 1);
                menuShowPage();
            } else {
                dismissOverlayMenu();
            }
        });
    }

    private void dismissOverlayMenu() {
        main.post(() -> {
            if (menuOverlay != null && menuWm != null) {
                try {
                    menuWm.removeView(menuOverlay);
                } catch (Throwable ignored) {
                }
            }
            menuOverlay = null;
            menuStack.clear();
            navigator = null;
        });
    }

    /** Tools: the self-repair scan, spoken from wherever the user ran it. */
    /** "Scan for problems" from the menu: the same work as the healthScan command. */
    void scanForProblems() { runHealthScanService(); }

    private void runHealthScanService() {
        speak(getString(R.string.health_scan_running), true);
        new Thread(() -> {
            String rep = "";
            try {
                NvdaPy.ensure(this);
                rep = NvdaPy.healthScan(getApplicationContext().getCacheDir().getAbsolutePath(), false);
            } catch (Throwable ignored) {
            }
            JSONObject j;
            try { j = new JSONObject(rep == null || rep.isEmpty() ? "{}" : rep); }
            catch (Throwable e) { j = new JSONObject(); }
            JSONArray ps = j.optJSONArray("problems");
            if (ps == null) ps = new JSONArray();
            // The add-on half of the scan runs in Python; when it cannot answer at all the report
            // says so rather than reporting a healthy phone it never checked.
            if (rep == null || rep.isEmpty()) {
                addProblem(ps, "python", getString(R.string.health_python_down),
                        getString(R.string.health_python_down_detail), false, "", "");
            }
            phoneChecks(ps);
            int fixed = 0, left = 0;
            for (int i = 0; i < ps.length(); i++) {
                JSONObject p = ps.optJSONObject(i);
                if (p == null) continue;
                if (p.optBoolean("fixed")) fixed++; else left++;
            }
            try { j.put("problems", ps).put("fixedCount", fixed).put("unfixed", left); }
            catch (Throwable ignored) { }
            final int found = ps.length();
            final String msg = found == 0
                    ? getString(R.string.health_none)
                    : getString(R.string.health_done, found, fixed)
                            + (left > 0 ? " " + getString(R.string.health_left, left) : "");
            final String report = j.toString();
            main.post(() -> {
                speak(msg, true);
                if (found > 0) {
                    Intent i = new Intent(this, HealthReportActivity.class);
                    i.putExtra("report", report);
                    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    try { startActivity(i); } catch (Throwable ignored) { }
                }
            });
        }).start();
    }

    private static void addProblem(JSONArray ps, String id, String summary, String detail, boolean fixed,
                                   String action, String actionLabel) {
        try {
            ps.put(new JSONObject().put("id", id).put("summary", summary).put("detail", detail)
                    .put("fixed", fixed).put("action", action).put("actionLabel", actionLabel));
        } catch (Throwable ignored) { }
    }

    /** The phone-side checks of "Scan for problems": speech, storage, battery, notifications. */
    private void phoneChecks(JSONArray ps) {
        // Speech: the voice must be ready. If it is not, it is started again.
        try {
            if (speech == null || !speech.ready()) {
                if (speech != null) restartSpeech();
                for (int w = 0; w < 10 && (speech == null || !speech.ready()); w++) Thread.sleep(500);
                boolean ok = speech != null && speech.ready();
                addProblem(ps, "tts", ok ? getString(R.string.health_tts_restarted) : getString(R.string.health_tts_dead),
                        ok ? "" : getString(R.string.health_tts_dead_detail),
                        ok, ok ? "" : "tts", getString(R.string.health_action_tts));
            } else if (speech.engines().isEmpty()) {
                addProblem(ps, "tts_none", getString(R.string.health_tts_none),
                        getString(R.string.health_tts_none_detail), false, "tts", getString(R.string.health_action_tts));
            }
        } catch (Throwable ignored) { }
        // Storage: low space stops settings and add-ons from saving. The app's caches are cleared.
        try {
            java.io.File data = getFilesDir();
            long free = data.getUsableSpace();
            if (free < 200L * 1024 * 1024) {
                long freed = deleteTree(getCacheDir(), true);
                long after = data.getUsableSpace();
                boolean ok = after >= 200L * 1024 * 1024;
                addProblem(ps, "storage", ok ? getString(R.string.health_storage_cleared, (int) (freed / (1024 * 1024)))
                                : getString(R.string.health_storage_full, (int) (after / (1024 * 1024))),
                        ok ? "" : getString(R.string.health_storage_full_detail), ok,
                        ok ? "" : "storage", getString(R.string.health_action_storage));
            }
        } catch (Throwable ignored) { }
        // Battery optimisation can stop the screen reader in the background.
        try {
            android.os.PowerManager pm = getSystemService(android.os.PowerManager.class);
            if (pm != null && !pm.isIgnoringBatteryOptimizations(getPackageName())) {
                addProblem(ps, "battery", getString(R.string.health_battery),
                        getString(R.string.health_battery_detail), false, "battery", getString(R.string.health_action_battery));
            }
        } catch (Throwable ignored) { }
        // Notifications: add-ons and updates tell you things through them.
        try {
            android.app.NotificationManager nm = getSystemService(android.app.NotificationManager.class);
            if (nm != null && !nm.areNotificationsEnabled()) {
                addProblem(ps, "notifications", getString(R.string.health_notifications),
                        getString(R.string.health_notifications_detail), false, "notifications",
                        getString(R.string.health_action_notifications));
            }
        } catch (Throwable ignored) { }
    }

    /** Deletes a folder's contents and returns the bytes removed. The root itself is kept when
     *  keepRoot is set, because the cache folder must still exist afterwards. */
    private static long deleteTree(java.io.File f, boolean keepRoot) {
        long n = 0;
        if (f == null || !f.exists()) return 0;
        java.io.File[] kids = f.listFiles();
        if (kids != null) for (java.io.File k : kids) n += deleteTree(k, false);
        if (!keepRoot) {
            long len = f.isFile() ? f.length() : 0;
            if (f.delete()) n += len;
        }
        return n;
    }


    /** Runs on the Python thread for sequential screen-reader core work. */
    void runOnPyThread(Runnable r) {
        pyThread.execute(r);
    }

    /** Runs add-on dialog actions on a pooled worker thread so a modal ShowModal() dialog
     *  never deadlocks button taps inside the modal dialog or blocks screen-reader events. */
    void runFormAction(Runnable r) {
        formExecutor.execute(r);
    }

    // --- add-on forms and auto clicking --------------------------------------------------------

    /** Draws an add-on dialog (recorded by the wx stand-in) as a form. */
    public void pyShowForm(String payload) {
        main.post(() -> {
            WxFormActivity.show(this, payload);
            // Announce what opened as a dialog, not as a heading: the form's title first,
            // then the word "dialog".
            try {
                String title = new org.json.JSONObject(payload).optString("title", "");
                speak(getString(R.string.wx_dialog_announce, title), false);
            } catch (Throwable ignored) { }
        });
    }

    public void pyUpdateForm(String payload) {
        WxFormActivity.update(payload);
    }

    public void pyCloseForm(String token) {
        WxFormActivity.close(token);
    }

    /** Opens Markdown or HTML add-on documentation in an accessible WebView. */
    public void pyShowMarkdownHelp(String title, String content, boolean isHtml) {
        main.post(() -> {
            try {
                MarkdownHelpActivity.open(this, title, content, isHtml);
            } catch (Throwable t) {
                Log.w(TAG, "pyShowMarkdownHelp", t);
            }
        });
    }

    // ---- Android Microphone (AudioRecord) bridge for voice/recording add-ons ----
    private final java.util.concurrent.ConcurrentHashMap<Integer, android.media.AudioRecord> micRecorders =
            new java.util.concurrent.ConcurrentHashMap<>();
    private final java.util.concurrent.atomic.AtomicInteger micNextHandle = new java.util.concurrent.atomic.AtomicInteger(1);

    public boolean pyMicAvailable() {
        try {
            return checkSelfPermission(android.Manifest.permission.RECORD_AUDIO)
                    == android.content.pm.PackageManager.PERMISSION_GRANTED;
        } catch (Throwable t) {
            return false;
        }
    }

    public int pyMicOpen(int sampleRate, int channels) {
        try {
            if (!pyMicAvailable()) return -1;
            int chIn = channels >= 2
                    ? android.media.AudioFormat.CHANNEL_IN_STEREO
                    : android.media.AudioFormat.CHANNEL_IN_MONO;
            int enc = android.media.AudioFormat.ENCODING_PCM_16BIT;
            int min = android.media.AudioRecord.getMinBufferSize(sampleRate, chIn, enc);
            if (min <= 0) return -1;
            int bufSize = Math.max(min * 2, 4096);
            android.media.AudioRecord rec = new android.media.AudioRecord(
                    android.media.MediaRecorder.AudioSource.MIC,
                    sampleRate, chIn, enc, bufSize);
            if (rec.getState() != android.media.AudioRecord.STATE_INITIALIZED) {
                rec.release();
                return -1;
            }
            rec.startRecording();
            int h = micNextHandle.incrementAndGet();
            micRecorders.put(h, rec);
            return h;
        } catch (Throwable t) {
            Log.w(TAG, "pyMicOpen", t);
            return -1;
        }
    }

    public byte[] pyMicRead(int handle, int numBytes) {
        try {
            android.media.AudioRecord rec = micRecorders.get(handle);
            if (rec == null || numBytes <= 0) return new byte[0];
            byte[] buf = new byte[Math.min(numBytes, 262144)];
            int n = rec.read(buf, 0, buf.length);
            if (n <= 0) return new byte[0];
            if (n == buf.length) return buf;
            return java.util.Arrays.copyOf(buf, n);
        } catch (Throwable t) {
            Log.w(TAG, "pyMicRead", t);
            return new byte[0];
        }
    }

    public void pyMicClose(int handle) {
        try {
            android.media.AudioRecord rec = micRecorders.remove(handle);
            if (rec != null) {
                try { rec.stop(); } catch (Throwable ignored) {}
                rec.release();
            }
        } catch (Throwable ignored) {}
    }

    /**
     * Clicks the first visible control whose text or description equals one of the wanted texts
     * (case-insensitive), optionally only within one app. Used by auto-clickable add-ons such as
     * the YouTube ad skipper. Returns whether something was clicked.
     */
    public boolean pyFindAndClick(String textsJson, String wantedPackage) {
        try {
            JSONArray arr = new JSONArray(textsJson);
            java.util.HashSet<String> want = new java.util.HashSet<>();
            for (int i = 0; i < arr.length(); i++) {
                String t = arr.optString(i).trim().toLowerCase(java.util.Locale.ROOT);
                if (!t.isEmpty()) want.add(t);
            }
            if (want.isEmpty()) return false;
            String pkg = wantedPackage == null ? "" : wantedPackage.trim();
            AccessibilityNodeInfo root = getRootInActiveWindow();
            if (root == null) return false;
            int[] budget = {4000};
            return findClickable(root, want, pkg, 0, budget);
        } catch (Throwable t) {
            Log.w(TAG, "findAndClick", t);
            return false;
        }
    }

    private static boolean findClickable(AccessibilityNodeInfo n, java.util.Set<String> want,
            String pkg, int depth, int[] budget) {
        if (n == null || depth > 30 || budget[0]-- <= 0) return false;
        if (!n.isVisibleToUser()) return false;
        boolean pkgOk = pkg.isEmpty()
                || (n.getPackageName() != null && pkg.contentEquals(n.getPackageName()));
        if (pkgOk) {
            CharSequence tc = n.getText();
            CharSequence dc = n.getContentDescription();
            String text = tc == null ? "" : tc.toString().trim().toLowerCase(java.util.Locale.ROOT);
            String desc = dc == null ? "" : dc.toString().trim().toLowerCase(java.util.Locale.ROOT);
            if (want.contains(text) || want.contains(desc)) {
                AccessibilityNodeInfo p = n;
                for (int i = 0; i < 6 && p != null; i++) {
                    if (p.isClickable() && p.performAction(AccessibilityNodeInfo.ACTION_CLICK)) {
                        return true;
                    }
                    p = p.getParent();
                }
            }
        }
        for (int i = 0; i < n.getChildCount(); i++) {
            if (findClickable(n.getChild(i), want, pkg, depth + 1, budget)) return true;
        }
        return false;
    }

    private JSONArray mergeFailed(JSONArray a, JSONArray b) {
        try {
            java.util.LinkedHashMap<String, JSONObject> out = new java.util.LinkedHashMap<>();
            for (int i = 0; i < a.length(); i++) {
                JSONObject o = a.optJSONObject(i);
                if (o != null) out.put(o.optString("name"), o);
            }
            for (int i = 0; i < b.length(); i++) {
                JSONObject o = b.optJSONObject(i);
                if (o != null) out.put(o.optString("name"), o);
            }
            JSONArray r = new JSONArray();
            for (JSONObject o : out.values()) r.put(o);
            return r;
        } catch (Throwable t) {
            return b;
        }
    }

    /** Copies one bundled add-on out of the assets; returns its path, or "" if it is not there. */
    private String bundledAddOn(String asset, String name) {
        try {
            java.io.File dir = new java.io.File(getApplicationContext().getFilesDir(), "defaults");
            if (!dir.exists()) dir.mkdirs();
            java.io.File out = new java.io.File(dir, name);
            if (!out.exists() || out.length() == 0) {
                try (java.io.InputStream in = getAssets().open(asset);
                     java.io.FileOutputStream fos = new java.io.FileOutputStream(out)) {
                    byte[] buf = new byte[8192];
                    int n;
                    while ((n = in.read(buf)) > 0) fos.write(buf, 0, n);
                }
            }
            return out.getAbsolutePath();
        } catch (Throwable t) {
            Log.w(TAG, "bundled add-on asset " + asset, t);
            return "";
        }
    }

    /** Navigation Sound Effects, the one add-on the APK ships and installs itself. */
    private String navSoundsAsset() {
        return bundledAddOn("addonLibrary/navSounds.nvda-addon", "navSounds.nvda-addon");
    }

    /** The YouTube ad skipper: shipped, installed once, and left off until the person turns it on. */
    private String youTubeSkipAsset() {
        return bundledAddOn("addons/youtubeSkip.nvda-addon", "youtubeSkip.nvda-addon");
    }

    /** A small notification so the NVDA menu is one tap away from any app. */
    private void postMenuNotification() {
        try {
            if (Build.VERSION.SDK_INT >= 33
                    && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)
                    != android.content.pm.PackageManager.PERMISSION_GRANTED) return;
            NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
            if (nm == null) return;
            if (Build.VERSION.SDK_INT >= 26) {
                NotificationChannel channel = new NotificationChannel(CHANNEL_ID,
                        getString(R.string.notif_channel), NotificationManager.IMPORTANCE_LOW);
                nm.createNotificationChannel(channel);
            }
            Intent menu = new Intent(this, NvdaMenuActivity.class);
            menu.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            PendingIntent pi = PendingIntent.getActivity(this, 1, menu,
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            Notification.Builder b = Build.VERSION.SDK_INT >= 26
                    ? new Notification.Builder(this, CHANNEL_ID)
                    : new Notification.Builder(this);
            b.setSmallIcon(android.R.drawable.ic_menu_manage)
                    .setContentTitle(getString(R.string.notif_title))
                    .setContentText(getString(R.string.notif_text))
                    .setContentIntent(pi)
                    .setAutoCancel(true);
            nm.notify(NOTIFICATION_ID, b.build());
        } catch (Throwable t) {
            Log.w(TAG, "menu notification", t);
        }
    }

    private static final String CHANNEL_ID = "nvidiator";
    private static final int NOTIFICATION_ID = 10;

    void openConsole() {
        takeSnapshot();
        openActivity(PythonConsoleActivity.class);
    }


    /** Turns the screen reader off. With switchToTalkBack and the secure settings permission, TalkBack is turned on in its place. */
    public void exitScreenReader(boolean switchToTalkBack) {
        if (exiting) return;
        exiting = true;
        // Turned off from inside the app, by the person: nothing to tell them about it afterwards.
        ReaderWatch.wantOff(this);
        stopSayAll();
        try { NvdaPy.saveConfig(); } catch (Throwable ignored) {}
        boolean switched = false;
        if (switchToTalkBack) switched = TalkBackSwitch.toTalkBack(this);
        Sounds.play("exit");
        if (!switched) {
            // Disable accessibility service first (short beat for the single exit chime) so duplicate chimes never fire.
            main.postDelayed(this::disableSelfSafely, 450);
        }
    }

    /** Restarts NVDA cleanly: plays shutdown chime, reloads speech & add-ons, then plays startup chime. */
    public void restartNvda() {
        stopSayAll();
        Sounds.play("exit");
        pyThread.execute(() -> {
            try { NvdaPy.saveConfig(); } catch (Throwable ignored) {}
            try { Thread.sleep(380); } catch (InterruptedException ignored) {}
            JSONArray failed = Addons.started() ? Addons.restart() : new JSONArray();
            if (Addons.speechHooks()) {
                try { NvdaPy.filterSpeech("NVDA"); } catch (Throwable ignored) {}
            }
            main.post(() -> {
                if (speech != null) speech.restart();
                Sounds.play("start");
                if (failed.length() > 0) reportAddonFailures(failed);
            });
        });
    }

    boolean isTalkBackOn() {
        AccessibilityManager am = (AccessibilityManager) getSystemService(Context.ACCESSIBILITY_SERVICE);
        if (am == null) return false;
        for (AccessibilityServiceInfo s : am.getEnabledAccessibilityServiceList(AccessibilityServiceInfo.FEEDBACK_ALL_MASK)) {
            String id = s.getId();
            if (ReaderSwitch.isTalkBack(id)) return true;
        }
        return false;
    }

    // ------------------------------------------------------------------ Python console API (androidApi.py)

    public AccessibilityNodeInfo pyGetFocus() {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        AccessibilityNodeInfo f = root == null ? null : root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        return f != null ? f : navigator;
    }

    public AccessibilityNodeInfo pyGetNavigator() { return navigator; }
    public AccessibilityNodeInfo pyGetForeground() { return getRootInActiveWindow(); }

    public AccessibilityNodeInfo pySnapshot(String name) {
        switch (name) {
            case "focus": return snapFocus != null ? snapFocus : pyGetFocus();
            case "nav": return snapNav != null ? snapNav : navigator;
            case "fg": return snapFg != null ? snapFg : getRootInActiveWindow();
            default: return null;
        }
    }

    public boolean pyNavigateTo(AccessibilityNodeInfo n) {
        if (n == null) return false;
        main.post(() -> setNavigator(n, true, true));
        return true;
    }

    public String pyDescribe(AccessibilityNodeInfo n) { return describe(n, "query"); }

    public void pySpeakAndroidTts(String text) { if (speech != null && text != null && !text.isEmpty()) speech.speakDirectAndroidTts(text); }
    public void pyStopAndroidTts() { if (speech != null) speech.stopDirectAndroidTts(); }

    public void pySpeak(String text, boolean interrupt) {
        lastAddonSpeechAt = SystemClock.uptimeMillis(); main.post(() -> speakDirect(text, interrupt)); }

    /** A wx.DirDialog asked for a folder: open Android's directory picker for that token. */
    public void pyPickDirForForm(String token) {
        main.post(() -> {
            try {
                android.app.Activity host = WxFormActivity.currentForm;
                Intent i = new Intent(host != null ? host : this, DirPickerActivity.class);
                i.putExtra("token", token == null ? "" : token);
                if (host != null && !host.isFinishing()) {
                    host.startActivity(i);
                } else {
                    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    startActivity(i);
                }
            } catch (Throwable t) {
                Log.w(TAG, "pickDirForForm", t);
            }
        });
    }

    /** A wx form's drop area was tapped: open the file manager for that form's token. */
    public void pyPickFileForForm(String token) {
        main.post(() -> {
            try {
                android.app.Activity host = WxFormActivity.currentForm;
                Intent i = new Intent(host != null ? host : this, FilePickerActivity.class);
                i.putExtra("token", token == null ? "" : token);
                if (host != null && !host.isFinishing()) {
                    host.startActivity(i);
                } else {
                    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    startActivity(i);
                }
            } catch (Throwable t) {
                Log.w(TAG, "pickFileForForm", t);
            }
        });
    }


    public void pySpell(String text) {
        main.post(() -> {
            StringBuilder sb = new StringBuilder();
            for (int i = 0; i < Math.min(200, text.length()); i++) {
                if (sb.length() > 0) sb.append(", ");
                String c = NvdaPy.speakCharacter(String.valueOf(text.charAt(i)));
                sb.append(c == null ? String.valueOf(text.charAt(i)) : c);
            }
            speakRaw(sb.toString(), true);
        });
    }

    public void pyCancelSpeech() { main.post(() -> { if (speech != null) speech.cancel(); }); }
    public String pySpeechMode() { return Prefs.speechMode(this); }
    public void pyBeep(float hz, int length, int left, int right) { Tones.beep(hz, length, left, right); }
    public void pyPlaySound(String name) { main.post(() -> Sounds.play(name)); }

    // ---- raw PCM playback: add-ons that mix their own sound (nav sounds, audio themes) ----

    private android.media.AudioTrack pcmTrack;
    private long audioOutputs = 0;
    private int pcmSig = 0;

    /** Plays raw PCM bytes exactly as the add-on gave them (nav sounds' canonical player
     *  feeds stereo 48 kHz 16-bit, but any mono/stereo 8/16-bit format is rebuilt for). */
    public synchronized void pyPlayPcm(int channels, int samplesPerSec, int bitsPerSample, byte[] data) {
        try {
            if (data == null || data.length == 0 || !Prefs.sounds(this)) return;
            int chOut = channels >= 2 ? android.media.AudioFormat.CHANNEL_OUT_STEREO : android.media.AudioFormat.CHANNEL_OUT_MONO;
            int enc = bitsPerSample == 8 ? android.media.AudioFormat.ENCODING_PCM_8BIT : android.media.AudioFormat.ENCODING_PCM_16BIT;
            int sig = (channels << 20) | (samplesPerSec << 4) | bitsPerSample;
            if (pcmTrack == null || pcmSig != sig) {
                if (pcmTrack != null) {
                    try { pcmTrack.release(); } catch (Throwable ignored) { }
                    pcmTrack = null;
                }
                int min = android.media.AudioTrack.getMinBufferSize(samplesPerSec, chOut, enc);
                if (min <= 0) return;
                pcmTrack = new android.media.AudioTrack.Builder()
                        .setAudioAttributes(new android.media.AudioAttributes.Builder()
                                .setUsage(Prefs.b(this, "accessibilityStream", true)
                                        ? android.media.AudioAttributes.USAGE_ASSISTANCE_ACCESSIBILITY
                                        : android.media.AudioAttributes.USAGE_MEDIA)
                                .setContentType(android.media.AudioAttributes.CONTENT_TYPE_SONIFICATION)
                                .build())
                        .setAudioFormat(new android.media.AudioFormat.Builder()
                                .setSampleRate(samplesPerSec).setEncoding(enc).setChannelMask(chOut).build())
                        .setTransferMode(android.media.AudioTrack.MODE_STREAM)
                        .setBufferSizeInBytes(Math.max(min * 2, 16384))
                        .build();
                pcmSig = sig;
            }
            try { pcmTrack.pause(); pcmTrack.flush(); } catch (Throwable ignored) { }
            pcmTrack.write(data, 0, data.length);
            pcmTrack.play();
            audioOutputs++;
        } catch (Throwable t) {
            Log.w(TAG, "pyPlayPcm", t);
        }
    }

    /** Speech PCM (the bundled eSpeak engine): this is the reader's own voice, so it
     *  never obeys the sounds toggle and always rides the accessibility stream. */
    private final Object pcmLock = new Object();

    /** Plays one block of PCM from a Python synthesizer. Blocks are queued one after the
     *  other (2.2: the old code flushed the previous block, which cut every phrase but the
     *  last one). The write waits until the audio has been taken, so a synthesizer's speak
     *  returns at about the time the phrase ends; pyPcmStop empties the queue at once. */
    public void pySpeakPcm(int channels, int samplesPerSec, int bitsPerSample, byte[] data) {
        try {
            if (data == null || data.length == 0) return;
            android.media.AudioTrack t;
            synchronized (pcmLock) {
                int chOut = channels >= 2 ? android.media.AudioFormat.CHANNEL_OUT_STEREO : android.media.AudioFormat.CHANNEL_OUT_MONO;
                int enc = bitsPerSample == 8 ? android.media.AudioFormat.ENCODING_PCM_8BIT : android.media.AudioFormat.ENCODING_PCM_16BIT;
                int sig = 0x51000 | (channels << 20) | (samplesPerSec << 4) | bitsPerSample;
                if (pcmTrack == null || pcmSig != sig) {
                    if (pcmTrack != null) {
                        try { pcmTrack.release(); } catch (Throwable ignored) { }
                        pcmTrack = null;
                    }
                    int min = android.media.AudioTrack.getMinBufferSize(samplesPerSec, chOut, enc);
                    if (min <= 0) return;
                    int bufBytes = Math.max(min, 4096);
                    pcmTrack = new android.media.AudioTrack.Builder()
                            .setAudioAttributes(new android.media.AudioAttributes.Builder()
                                    .setUsage(android.media.AudioAttributes.USAGE_ASSISTANCE_ACCESSIBILITY)
                                    .setContentType(android.media.AudioAttributes.CONTENT_TYPE_SPEECH)
                                    .build())
                            .setAudioFormat(new android.media.AudioFormat.Builder()
                                    .setSampleRate(samplesPerSec).setEncoding(enc).setChannelMask(chOut).build())
                            .setTransferMode(android.media.AudioTrack.MODE_STREAM)
                            .setBufferSizeInBytes(bufBytes)
                            .build();
                    if (android.os.Build.VERSION.SDK_INT >= 31) {
                        try { pcmTrack.setStartThresholdInFrames(1); } catch (Throwable ignored) { }
                    }
                    pcmSig = sig;
                    pcmBufBytes = bufBytes;
                    pcmWritten = 0;
                }
                t = pcmTrack;
                try { t.play(); } catch (Throwable ignored) { }
                audioOutputs++;
            }
            // Pad very short utterances with brief silence so MODE_STREAM always flushes immediately
            byte[] payload = data;
            int minFlush = Math.max(pcmBufBytes, 4096);
            if (payload.length < minFlush) {
                payload = new byte[minFlush];
                System.arraycopy(data, 0, payload, 0, data.length);
            }
            int off = 0;
            while (off < payload.length) {
                int n = t.write(payload, off, payload.length - off, android.media.AudioTrack.WRITE_BLOCKING);
                if (n <= 0) break;     // stopped or flushed: the rest is dropped
                off += n;
            }
            int frameBytes = Math.max(1, (bitsPerSample / 8) * Math.max(1, channels));
            long addedFrames = off / frameBytes;
            pcmWritten += addedFrames;
            long expectedMs = Math.max(60L, (addedFrames * 1000L) / Math.max(1, samplesPerSec));
            // Let the audio play out before returning, bounded tightly to phrase duration.
            try {
                long deadline = SystemClock.uptimeMillis() + Math.min(30000L, expectedMs + 350L);
                while (SystemClock.uptimeMillis() < deadline
                        && t.getPlayState() == android.media.AudioTrack.PLAYSTATE_PLAYING
                        && (t.getPlaybackHeadPosition() & 0xFFFFFFFFL) < pcmWritten) {
                    Thread.sleep(15);
                }
            } catch (Throwable ignored) { }
        } catch (Throwable t) {
            Log.w(TAG, "pySpeakPcm", t);
        }
    }

    private volatile long pcmWritten = 0;
    private volatile int pcmBufBytes = 4096;

    /** How many real audio outputs (files, beeps, PCM) the reader has produced, so a
     *  synthesizer probe can tell sound from silence. */
    /** Advanced and Mouse settings read and write the SAME prefs the settings screen
     *  uses, so every knob has one real effect no matter which screen set it. */
    // ---- Android AudioManager bridge for NVDA's Audio Manager add-on (LibAudioMgr.dll) ----

    public String pyAudioGetStreams() {
        try {
            AudioManager am = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
            if (am == null) return "[]";
            int[][] defs = {
                {AudioManager.STREAM_MUSIC, 0},
                {AudioManager.STREAM_ACCESSIBILITY, 1},
                {AudioManager.STREAM_RING, 2},
                {AudioManager.STREAM_NOTIFICATION, 3},
                {AudioManager.STREAM_ALARM, 4},
                {AudioManager.STREAM_VOICE_CALL, 5},
            };
            String[] names = {"Media", "Nvidiator / Accessibility", "Ringtone", "Notifications", "Alarm", "Voice Call"};
            org.json.JSONArray arr = new org.json.JSONArray();
            for (int i = 0; i < defs.length; i++) {
                int sid = defs[i][0];
                int max = Math.max(1, am.getStreamMaxVolume(sid));
                int cur = am.getStreamVolume(sid);
                int pct = Math.round((cur * 100f) / max);
                boolean muted = false;
                try { muted = am.isStreamMute(sid); } catch (Throwable ignored) { }
                org.json.JSONObject o = new org.json.JSONObject();
                o.put("id", sid);
                o.put("name", names[i]);
                o.put("volume", pct);
                o.put("mute", muted);
                arr.put(o);
            }
            return arr.toString();
        } catch (Throwable t) {
            return "[]";
        }
    }

    public boolean pyAudioSetStreamVolume(int streamId, int percent) {
        try {
            AudioManager am = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
            if (am == null) return false;
            int max = Math.max(1, am.getStreamMaxVolume(streamId));
            int clamped = Math.max(0, Math.min(100, percent));
            int idx = Math.round((clamped / 100f) * max);
            am.setStreamVolume(streamId, idx, 0);
            return true;
        } catch (Throwable t) {
            return false;
        }
    }

    public boolean pyAudioSetStreamMute(int streamId, boolean mute) {
        try {
            AudioManager am = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
            if (am == null) return false;
            am.adjustStreamVolume(streamId, mute ? AudioManager.ADJUST_MUTE : AudioManager.ADJUST_UNMUTE, 0);
            return true;
        } catch (Throwable t) {
            return false;
        }
    }

    public boolean pyAudioGetMicMute() {
        try {
            AudioManager am = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
            return am != null && am.isMicrophoneMute();
        } catch (Throwable t) {
            return false;
        }
    }

    public boolean pyAudioSetMicMute(boolean mute) {
        try {
            AudioManager am = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
            if (am == null) return false;
            am.setMicrophoneMute(mute);
            return true;
        } catch (Throwable t) {
            return false;
        }
    }

    public String pyGetPref(String key) {
        switch (key) {
            case "exploreByTouch": return String.valueOf(Prefs.b(this, "exploreByTouch", true));
            case "audioDucking": return String.valueOf(Prefs.b(this, "audioDucking", true));
            case "mouseFollow": return String.valueOf(Prefs.b(this, "mouseFollow", false));
            case "mouseSpeed": return String.valueOf(Prefs.i(this, "mouseSpeed", 11));
            case "soundVolume": return String.valueOf(Sounds.getVolume());
            case "touchTypingSound": return String.valueOf(Prefs.b(this, "typingSound", false));
            case "rate": return String.valueOf(Prefs.i(this, Prefs.RATE, 50));
            case "pitch": return String.valueOf(Prefs.i(this, Prefs.PITCH, 50));
            case "inflection": return String.valueOf(Prefs.i(this, "inflection", 50));
            case "volume": return String.valueOf(Prefs.i(this, Prefs.VOLUME, 100));
            case "symbolLevel": return String.valueOf(Prefs.symbolLevel(this));
            case "language": return Prefs.s(this, Prefs.LANGUAGE, "en");
            case "voice": return Prefs.s(this, "voice", "");
            default: return "";
        }
    }

    public boolean pySetPref(String key, String value) {
        try {
            if (value == null) return false;
            switch (key) {
                case "speechMode":
                    if (!"off".equals(value) && !"beeps".equals(value) && !"talk".equals(value)) return false;
                    Prefs.get(this).edit().putString(Prefs.SPEECH_MODE, value).apply();
                    return true;
                case "exploreByTouch":
                    Prefs.get(this).edit().putBoolean("exploreByTouch", Boolean.parseBoolean(value)).apply();
                    return true;
                case "audioDucking": {
                    boolean on = Boolean.parseBoolean(value);
                    Prefs.get(this).edit().putBoolean("audioDucking", on).apply();
                    if (speech != null) speech.setDucking(on);
                    return true;
                }
                case "mouseFollow":
                    Prefs.get(this).edit().putBoolean("mouseFollow", Boolean.parseBoolean(value)).apply();
                    return true;
                case "mouseSpeed": {
                    int v = Math.max(1, Math.min(20, Integer.parseInt(value.trim())));
                    Prefs.get(this).edit().putInt("mouseSpeed", v).apply();
                    applyPointerSpeed(v);
                    return true;
                }
                case "soundVolume": {
                    int v = Math.max(0, Math.min(100, Integer.parseInt(value.trim())));
                    Sounds.setVolume(v);
                    return true;
                }
                default:
                    return false;
            }
        } catch (Throwable t) {
            Log.w(TAG, "pySetPref", t);
            return false;
        }
    }

    /** Maps 1..20 onto Android's pointer speed range (-7..7) for a real mouse. */
    public void applyPointerSpeed(int v) {
        try {
            if (!android.provider.Settings.System.canWrite(this)) return;
            int speed = Math.max(-7, Math.min(7, v - 11));
            android.provider.Settings.System.putInt(getContentResolver(), "pointer_speed", speed);
        } catch (Throwable t) {
            Log.w(TAG, "pointer speed", t);
        }
    }

    /** A pref changed on the settings screen: apply its real effect at once. */
    /** Reads the document formatting settings into the node reader. */
    void syncFormatting() {
        Nodes.reportTooltips = Prefs.reportTooltips(this);
        Nodes.reportHeadings = Prefs.reportHeadings(this);
        Nodes.reportLinks = Prefs.reportLinks(this);
        Nodes.invalidateStops();
    }

    public void applyPref(String key, String value) {
        try {
            if (Prefs.REPORT_TOOLTIPS.equals(key) || Prefs.REPORT_HEADINGS.equals(key) || Prefs.REPORT_LINKS.equals(key)) syncFormatting();
            if ("audioDucking".equals(key)) {
                if (speech != null) speech.setDucking(Boolean.parseBoolean(value));
            } else if ("soundVolume".equals(key)) {
                Sounds.setVolume(Integer.parseInt(value));
            } else if ("mouseSpeed".equals(key)) {
                applyPointerSpeed(Integer.parseInt(value));
            } else if ("listPosition".equals(key)) {
                Nodes.speakPosition = Boolean.parseBoolean(value);
            }
        } catch (Throwable t) {
            Log.w(TAG, "applyPref", t);
        }
    }

    public long pyAudioOutputCount() {
        return audioOutputs;
    }

    /** Sounds and tones live in their own classes; they call this so the synthesizer
     *  probe counts every real output, whatever played it. */
    public static void noteAudioOutput() {
        NvidiatorService s = instance;
        if (s != null) s.audioOutputs++;
    }

    /** Stops a raw PCM sound that is still sounding, so the next one starts clean. */
    public String pyEspeakDirs() {
        ensureEspeakNativeLoaded();
        try {
            android.content.Context dp = createDeviceProtectedStorageContext();
            java.io.File dir = ensureEspeakData(dp);
            if (dir == null) return "";
            return "{\"dataDir\":" + org.json.JSONObject.quote(dir.getAbsolutePath())
                    + ",\"libDir\":" + org.json.JSONObject.quote(getApplicationInfo().nativeLibraryDir) + "}";
        } catch (Throwable t) {
            Log.w(TAG, "pyEspeakDirs", t);
            return "";
        }
    }

    // ---- 2.7: one AudioTrack per Python WavePlayer (nvwave.WavePlayer, wave files, audio themes) ----

    private final java.util.concurrent.ConcurrentHashMap<Integer, android.media.AudioTrack> pcmPlayers =
            new java.util.concurrent.ConcurrentHashMap<>();
    private final java.util.concurrent.ConcurrentHashMap<Integer, float[]> pcmVols =
            new java.util.concurrent.ConcurrentHashMap<>();
    private final java.util.concurrent.ConcurrentHashMap<Integer, Integer> pcmRates =
            new java.util.concurrent.ConcurrentHashMap<>();
    private final java.util.concurrent.ConcurrentHashMap<Integer, Integer> pcmBufSizes =
            new java.util.concurrent.ConcurrentHashMap<>();
    private final java.util.concurrent.atomic.AtomicInteger pcmNextHandle = new java.util.concurrent.atomic.AtomicInteger(100);

    /** Opens a 16-bit PCM player (mono or stereo). Returns its handle, or -1 when the phone refuses. */
    public int pyPcmOpen(int channels, int samplesPerSec) {
        try {
            int chOut = channels >= 2 ? android.media.AudioFormat.CHANNEL_OUT_STEREO : android.media.AudioFormat.CHANNEL_OUT_MONO;
            int enc = android.media.AudioFormat.ENCODING_PCM_16BIT;
            int min = android.media.AudioTrack.getMinBufferSize(samplesPerSec, chOut, enc);
            if (min <= 0) return -1;
            // Low-latency streaming buffer so short UI clicks (30-80ms in navSounds and Audio Themes)
            // immediately reach Android's start threshold and play, while blocking write() loops keep
            // long sounds streaming cleanly to completion without cutting out.
            int bufSize = Math.max(min, 4096);
            android.media.AudioTrack t = new android.media.AudioTrack.Builder()
                    .setAudioAttributes(new android.media.AudioAttributes.Builder()
                            .setUsage(Prefs.b(this, "accessibilityStream", true)
                                    ? android.media.AudioAttributes.USAGE_ASSISTANCE_ACCESSIBILITY
                                    : android.media.AudioAttributes.USAGE_MEDIA)
                            .setContentType(android.media.AudioAttributes.CONTENT_TYPE_SONIFICATION)
                            .build())
                    .setAudioFormat(new android.media.AudioFormat.Builder()
                            .setSampleRate(samplesPerSec).setEncoding(enc).setChannelMask(chOut).build())
                    .setTransferMode(android.media.AudioTrack.MODE_STREAM)
                    .setBufferSizeInBytes(bufSize)
                    .build();
            if (Build.VERSION.SDK_INT >= 31) {
                try { t.setStartThresholdInFrames(1); } catch (Throwable ignored) {}
            }
            int h = pcmNextHandle.incrementAndGet();
            pcmPlayers.put(h, t);
            pcmVols.put(h, new float[]{1f, 1f});
            pcmRates.put(h, samplesPerSec);
            pcmBufSizes.put(h, bufSize);
            applyPcmVolume(h);
            return h;
        } catch (Throwable t) {
            Log.w(TAG, "pyPcmOpen", t);
            return -1;
        }
    }

    private void applyPcmVolume(int h) {
        android.media.AudioTrack t = pcmPlayers.get(h);
        float[] v = pcmVols.get(h);
        if (t == null || v == null) return;
        float sv = Sounds.volume;
        try { t.setStereoVolume(Math.max(0f, Math.min(1f, v[0] * sv)), Math.max(0f, Math.min(1f, v[1] * sv))); } catch (Throwable ignored) { }
    }

    /** Sets this player's left and right level (0.0 to 1.0). The NVDA sound volume setting is applied on top. */
    public void pyPcmVolume(int h, float left, float right) {
        float[] v = pcmVols.get(h);
        if (v == null) return;
        v[0] = left; v[1] = right;
        applyPcmVolume(h);
    }

    /** Plays 16-bit PCM. The call returns when the audio has been handed to the phone; the Python side calls it from a worker thread. */
    public void pyPcmWrite(int h, byte[] data) {
        try {
            android.media.AudioTrack t = pcmPlayers.get(h);
            if (t == null || data == null || data.length == 0) return;
            if (!Prefs.sounds(this)) return;
            applyPcmVolume(h);
            if (t.getPlayState() != android.media.AudioTrack.PLAYSTATE_PLAYING) t.play();
            int off = 0;
            while (off < data.length) {
                int n = t.write(data, off, data.length - off);
                if (n <= 0) break;
                off += n;
            }
            audioOutputs++;
            noteAudioOutput();
        } catch (Throwable ex) {
            Log.w(TAG, "pyPcmWrite", ex);
        }
    }

    public void pyPcmStopH(int h) {
        try {
            android.media.AudioTrack t = pcmPlayers.get(h);
            if (t != null) { t.pause(); t.flush(); }
        } catch (Throwable ignored) { }
    }

    public void pyPcmPauseH(int h, boolean pause) {
        try {
            android.media.AudioTrack t = pcmPlayers.get(h);
            if (t == null) return;
            if (pause) t.pause(); else t.play();
        } catch (Throwable ignored) { }
    }

    /** Plays this player's audio faster or slower (1.0 is normal): pitch for positional sound. */
    public void pyPcmPitch(int h, float ratio) {
        try {
            android.media.AudioTrack t = pcmPlayers.get(h);
            Integer r = pcmRates.get(h);
            if (t == null || r == null) return;
            t.setPlaybackRate(Math.max(1000, Math.min(192000, Math.round(r * ratio))));
        } catch (Throwable ignored) { }
    }

    public void pyPcmCloseH(int h) {
        try {
            android.media.AudioTrack t = pcmPlayers.remove(h);
            pcmVols.remove(h); pcmRates.remove(h); pcmBufSizes.remove(h);
            if (t != null) { try { t.pause(); t.flush(); } catch (Throwable ignored) { } t.release(); }
        } catch (Throwable ignored) { }
    }

    public void pyPcmStop() {
        try {
            android.media.AudioTrack t = pcmTrack;
            if (t != null) { t.stop(); t.flush(); pcmWritten = 0; }
        } catch (Throwable ignored) { }
    }

    // ---- the NVDA folder: one place in the file manager for everything the user manages ----

    private boolean nvdaFolderReady = false;
    private final java.util.Set<String> nvdaInboxSeen = new java.util.HashSet<>();

    /** Watches for the All-files-access permission. When it arrives (or was already given)
     *  the NVDA folder appears in the file manager, NVDA's sounds are copied into it, and
     *  .nvda-addon files dropped in are installed on their own. While the permission is
     *  missing, nothing happens and nothing is spoken. */
    private void nvdaFolderTick() {
        // Shared storage (the NVDA folder) cannot be read before the first unlock.
        try { if (!lockedNow()) nvdaFolderScan(); } catch (Throwable t) { Log.w(TAG, "nvdaFolder", t); }
        main.postDelayed(this::nvdaFolderTick, 4000);
    }

    private void nvdaFolderScan() {
        boolean granted = Build.VERSION.SDK_INT < 30 || android.os.Environment.isExternalStorageManager();
        // Without All files access the folder is simply not used. Nothing is spoken and no
        // settings screen is opened at start; the permission is offered in Settings, Add-ons.
        if (!granted) {
            return;
        }
        java.io.File base = new java.io.File(android.os.Environment.getExternalStorageDirectory(), "NVDA");
        if (!nvdaFolderReady) {
            // Announce only the first real creation. The folder already being there (or
            // Prefs remembering the announcement) must never make the reader talk about
            // it again on every restart.
            boolean fresh = !base.isDirectory();
            boolean announce = fresh && !Prefs.b(this, "nvdaFolderAnnounced", false);
            base.mkdirs();
            new java.io.File(base, "addons").mkdirs();
            copyWaves(new java.io.File(base, "sounds"));
            writeReadme(base);
            nvdaFolderReady = true;
            if (announce) {
                Prefs.put(this, "nvdaFolderAnnounced", true);
                final String msg = getString(R.string.nvda_folder_ready);
                main.post(() -> speakRaw(msg, true));
            }
        }
        if (Addons.started()) scanInbox(base);
    }

    /** Asks about every .nvda-addon found in NVDA/addons or the NVDA folder itself. A file is
     *  asked about once per session; when its name, size or date changes it is asked about again,
     *  so an updated package can simply replace the old one.
     *
     *  Nothing here installs. An add-on is arbitrary Python, and it would run inside this
     *  process, which holds an accessibility service, all files access, the clipboard and the
     *  microphone. So the user says yes first: this opens the same confirmation "open with"
     *  uses, with the same summary, version and permission list. */
    private void scanInbox(java.io.File base) {
        java.io.File[] dirs = {new java.io.File(base, "addons"), base};
        for (java.io.File dir : dirs) {
            java.io.File[] files = dir.listFiles((d, n) -> n.toLowerCase(java.util.Locale.ROOT).endsWith(".nvda-addon"));
            if (files == null) continue;
            for (java.io.File f : files) {
                String key = f.getName() + ":" + f.length() + ":" + f.lastModified();
                if (nvdaInboxSeen.contains(key)) continue;
                if (alreadyInstalled(f)) { nvdaInboxSeen.add(key); continue; }
                // Seen only once the confirmation actually opened. It is a background activity
                // start, which a service is sometimes not allowed to make; marking the file seen
                // first meant that package was never mentioned again, by anything.
                if (askToInstall(f)) nvdaInboxSeen.add(key);
            }
        }
    }

    /** True when this package is already installed at exactly this version, which is what is left
     *  in the folder after the user installed it from there. Asking again would be noise. */
    private boolean alreadyInstalled(java.io.File f) {
        try {
            org.json.JSONObject info = Addons.bundleInfo(f.getAbsolutePath());
            String version = info.optString("version", "");
            String installed = info.isNull("installedVersion") ? null : info.optString("installedVersion", "");
            return InboxPolicy.decide(version, installed) == InboxPolicy.Decision.ALREADY_INSTALLED;
        } catch (Throwable t) {
            // Not a package we can read: let the confirmation say so rather than guess here.
            return false;
        }
    }

    /** Opens the install confirmation for a package found in the NVDA folder. Returns true when
     *  the confirmation opened, so the caller knows the file was actually brought to the user. */
    private boolean askToInstall(java.io.File f) {
        try {
            android.content.Intent i = new android.content.Intent(this, InstallAddonActivity.class);
            i.setData(android.net.Uri.fromFile(f));
            i.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
            return true;
        } catch (Throwable t) {
            Log.w(TAG, "add-on confirmation", t);
            // No dialog possible: say where the file is, but still do not install it.
            final String text = m("nvdaFolderNeedsConfirm",
                    "An add-on is waiting in the NVDA folder. Open it from the file manager to install it.");
            main.post(() -> speak(text, true));
            return false;
        }
    }

    /** Copies NVDA's own sounds into NVDA/sounds, so the folder is not empty and the
     *  sounds are visible (and swappable) in the file manager. */
    private void copyWaves(java.io.File dir) {
        try {
            for (String n : Sounds.NAMES) {
                java.io.File out = new java.io.File(dir, n + ".wav");
                if (out.isFile()) continue;
                try (android.content.res.AssetFileDescriptor fd = getAssets().openFd("waves/" + n + ".wav");
                     java.io.InputStream in = fd.createInputStream();
                     java.io.FileOutputStream fo = new java.io.FileOutputStream(out)) {
                    byte[] buf = new byte[8192];
                    int r;
                    while ((r = in.read(buf)) > 0) fo.write(buf, 0, r);
                } catch (Throwable ignored) { }
            }
        } catch (Throwable t) { Log.w(TAG, "copyWaves", t); }
    }

    private static final String README_TEXT = "Nvidiator's NVDA folder - everything you manage, in one place.\n\n"
            + "NVDA/addons : copy .nvda-addon files here. Nvidiator asks you to install each one\n"
            + "  the next time it starts; nothing installs unless you say yes.\n"
            + "  It asks again when the file's name, size or date changes, so an updated\n"
            + "  package can simply replace the old one.\n"
            + "NVDA/sounds : Nvidiator's sounds, for reference.\n";

    private void writeReadme(java.io.File base) {
        java.io.File f = new java.io.File(base, "README.txt");
        try {
            if (f.isFile()) {
                // A README written by an older build says add-ons install on their own, which was
                // never true. Replace exactly that wording, and leave anything the user added alone.
                String old = new String(java.nio.file.Files.readAllBytes(f.toPath()),
                        java.nio.charset.StandardCharsets.UTF_8);
                if (old.contains("They install on their own.")) {
                    String fixed = old.replace("NVDA/addons : copy .nvda-addon files here. They install on their own.\n"
                            + "  Installing again happens when the file's name, size or date changes,\n"
                            + "  so an updated package can simply replace the old one.\n",
                            "NVDA/addons : copy .nvda-addon files here. Nvidiator asks you to install each one\n"
                            + "  the next time it starts; nothing installs unless you say yes.\n"
                            + "  It asks again when the file's name, size or date changes, so an updated\n"
                            + "  package can simply replace the old one.\n");
                    if (!fixed.equals(old)) {
                        try (java.io.FileOutputStream fo = new java.io.FileOutputStream(f)) {
                            fo.write(fixed.getBytes(java.nio.charset.StandardCharsets.UTF_8));
                        }
                    }
                }
                return;
            }
            try (java.io.FileOutputStream fo = new java.io.FileOutputStream(f)) {
                fo.write(README_TEXT.getBytes(java.nio.charset.StandardCharsets.UTF_8));
            }
        } catch (Throwable t) { Log.w(TAG, "writeReadme", t); }
    }

    // ---- core mode: the reader keeps working while (or whether) Python can start ----------

    /** True when the Python interpreter is not available (direct boot before the first
     *  unlock, or a broken start). Navigation, explore by touch and sounds stay alive in
     *  plain Java; speech comes from the phone's synthesizer when it is up. */
    volatile boolean coreMode = false;
    private boolean fingerDown = false;
    private Runnable liftTypeFallback;
    private AccessibilityNodeInfo liftTypeKey;
    private boolean liftTypeDone = false;
    private boolean coreReceiverRegistered = false;

    private void registerCoreReceiver() {
        if (coreReceiverRegistered) return;
        coreReceiverRegistered = true;
        android.content.IntentFilter f = new android.content.IntentFilter();
        f.addAction(Intent.ACTION_USER_UNLOCKED);
        f.addAction(Intent.ACTION_BOOT_COMPLETED);
        f.addAction(Intent.ACTION_SCREEN_ON);
        registerReceiver(coreReceiver, f);
    }

    private final android.content.BroadcastReceiver coreReceiver = new android.content.BroadcastReceiver() {
        @Override public void onReceive(Context context, Intent intent) {
            String a = intent == null ? "" : intent.getAction();
            if (Intent.ACTION_USER_UNLOCKED.equals(a)) {
                // The user data partition is decrypted now: Python can start, so the full
                // reader comes back if core mode had taken over.
                onUserUnlocked();
            } else if (Intent.ACTION_SCREEN_ON.equals(a) || Intent.ACTION_BOOT_COMPLETED.equals(a)) {
                main.postDelayed(() -> { if (!NvdaPy.ready()) new Thread(() -> NvdaPy.ensure(NvidiatorService.this)).start(); }, 2500);
            }
        }
    };

    /** True while the reader runs without its Python core (direct boot, or the watchdog's
     *  recovery mode). The NVDA menu uses this to put Recovery on top. */
    public boolean isInCoreMode() {
        return coreMode || NvdaPy.frozen();
    }

    private void coreModeCheck() {
        if (coreMode) return;
        boolean locked = lockedNow();
        if (!CoreMode.enter(NvdaPy.ready(), locked)) return;
        coreMode = true;
        if (locked) {
            Sounds.play("start");
            return;
        }
        Log.w(TAG, "Python not ready after 12s: core mode");
        try { Sounds.play("start"); } catch (Throwable ignored) {}
        speak(getString(R.string.core_mode_notice), false);
    }

    // ---- watchdog: the core must answer, or recovery begins ---------------------------------
    //
    // Every so often a probe thread asks Python's ping() to answer "pong" within twenty
    // seconds. A probe that never comes back says the interpreter is wedged: first NVDA
    // itself is restarted (add-ons unloaded, panels cleared, the running set rebuilt);
    // if even that cannot make the core answer, the reader drops to core mode - eSpeak
    // (or the phone's synthesizer), navigation and explore in plain Java, add-ons out of
    // the way, and a Recovery screen in the NVDA menu. The first healthy answer arms the
    // watchdog, so start-up can never trip it.

    private volatile boolean recovering = false;
    private volatile boolean watchdogArmed = false;
    private volatile boolean coreResponsive = false;
    private Thread watchdogThread;

    private void startWatchdog() {
        if (watchdogThread != null) return;
        NvdaPy.initSkip(this);
        watchdogThread = new Thread(this::watchdogLoop, "NvidiatorWatchdog");
        watchdogThread.setDaemon(true);
        watchdogThread.start();
    }

    // 2.5 watchdog. A beat is any proof that Python is alive: a pong from its main loop, a
    // progress beat sent by Python during a long job, or any finished call. Missed beats are
    // counted every 3 seconds. It does not count while the screen is off, the phone dozes, the
    // process was paused (the loop itself woke up late), or a known long job runs (start-up,
    // add-on load, settings, eSpeak load, install) - those get a much longer allowance. When it
    // is really frozen it writes the Java and Python thread stacks to the log, remembers what was
    // running so the next try can skip it, restarts NVDA, and if that fails restarts the whole
    // process cleanly (Android starts the accessibility service again).
    private static final int WD_STEP_MS = 5000;
    private static final int WD_MISSED_NORMAL = 10;     // 50 s
    private static final int WD_MISSED_HEAVY = 48;      // 4 minutes
    private final java.util.concurrent.atomic.AtomicBoolean pingOut = new java.util.concurrent.atomic.AtomicBoolean(false);

    private boolean deviceResting() {
        try {
            android.os.PowerManager pm = (android.os.PowerManager) getSystemService(POWER_SERVICE);
            if (pm == null) return false;
            if (!pm.isInteractive()) return true;
            if (Build.VERSION.SDK_INT >= 23 && pm.isDeviceIdleMode()) return true;
        } catch (Throwable ignored) { }
        return false;
    }

    private void watchdogLoop() {
        final long loopStart = SystemClock.uptimeMillis();
        long lastWake = SystemClock.uptimeMillis();
        NvdaPy.beat();
        while (true) {
            try { Thread.sleep(WD_STEP_MS); } catch (InterruptedException e) { return; }
            long now = SystemClock.uptimeMillis();
            boolean paused = now - lastWake > WD_STEP_MS * 3L;   // the process was frozen by the phone
            lastWake = now;
            if (!NvdaPy.ready() || recovering || lockedNow()) { NvdaPy.beat(); continue; }
            if (now - loopStart < 120000L) { NvdaPy.beat(); continue; }   // 2.7.1: 2 minutes of grace at start
            if (paused || deviceResting()) { NvdaPy.beat(); continue; }
            if (pingOut.compareAndSet(false, true)) {
                Thread t = new Thread(() -> {
                    try { if (NvdaPy.ping()) { coreResponsive = true; watchdogArmed = true; } }
                    finally { pingOut.set(false); }
                }, "NvidiatorPing");
                t.setDaemon(true);
                t.start();
            }
            long missedMs = now - NvdaPy.lastBeat;
            int missed = (int) (missedMs / WD_STEP_MS);
            boolean heavy = NvdaPy.heavyNow() || !addOnsFleetLoaded;
            int limit = heavy ? WD_MISSED_HEAVY : WD_MISSED_NORMAL;
            if (missed < limit) continue;
            if (!watchdogArmed || coreMode || NvdaPy.frozen()) continue;
            freezeRecovery(missed);
        }
    }

    private volatile boolean addOnsFleetLoaded = true;

    private void freezeRecovery(int missed) {
        recovering = true;
        Object[] what = NvdaPy.oldestInflight();
        String fn = what == null ? "" : (String) what[0];
        String key = what == null ? "" : String.valueOf(what[1]);
        Log.w(TAG, "watchdog: " + missed + " beats missed; running: " + (what == null ? "nothing (main loop stuck)" : fn + "(" + key + ") for " + what[2] + " ms"));
        try {
            for (java.util.Map.Entry<Thread, StackTraceElement[]> en : Thread.getAllStackTraces().entrySet()) {
                StringBuilder sb = new StringBuilder("watchdog stack of ").append(en.getKey().getName()).append(":");
                for (StackTraceElement el : en.getValue()) sb.append("\n    at ").append(el);
                Log.w(TAG, sb.toString());
            }
        } catch (Throwable t) { Log.w(TAG, "stack dump", t); }
        final Thread dump = new Thread(() -> Log.w(TAG, "watchdog python stacks:\n" + NvdaPy.dumpPythonStacks()), "NvidiatorDump");
        dump.setDaemon(true);
        dump.start();
        try { dump.join(4000); } catch (InterruptedException ignored) { }
        NvdaPy.rememberFrozen(fn, key);
        coreSpeak(getString(R.string.wd_frozen_notice));
        try {
            Thread probe = new Thread(() -> NvdaPy.reboot(), "NvidiatorReboot");
            probe.setDaemon(true);
            probe.start();
            probe.join(30000);
        } catch (InterruptedException ignored) { }
        if (probeCore(20000)) {
            Log.i(TAG, "watchdog: reboot answered, NVDA is back");
            NvdaPy.beat();
            main.post(() -> {
                try { restartAddons(); } catch (Throwable ignored) { }
                coreSpeak(getString(R.string.wd_recovered));
            });
            recovering = false;
            return;
        }
        // Restart the whole process cleanly, at most once every two minutes. Android starts the
        // accessibility service again by itself and Python starts fresh.
        android.content.SharedPreferences wp = getSharedPreferences("watchdog", MODE_PRIVATE);
        long lastKill = wp.getLong("lastKill", 0);
        if (System.currentTimeMillis() - lastKill > 120000) {
            wp.edit().putLong("lastKill", System.currentTimeMillis()).commit();
            Log.w(TAG, "watchdog: reboot did not answer, restarting the process");
            coreSpeak(getString(R.string.wd_restarting));
            try { Thread.sleep(1500); } catch (InterruptedException ignored) { }
            android.os.Process.killProcess(android.os.Process.myPid());
            return;
        }
        Log.w(TAG, "watchdog: restarted recently, entering core mode");
        NvdaPy.freeze();
        coreMode = true;
        coreSpeak(getString(R.string.wd_core_mode));
        recovering = false;
    }

    /** One probe: true when ping answered within timeoutMs. Runs on its own thread, so a
     *  wedged core costs this thread only, never the reader. */
    private boolean probeCore(long timeoutMs) {
        final java.util.concurrent.atomic.AtomicBoolean answered =
                new java.util.concurrent.atomic.AtomicBoolean(false);
        Thread probe = new Thread(() -> answered.set(NvdaPy.ping()), "NvidiatorPing");
        probe.setDaemon(true);
        probe.start();
        try {
            probe.join(timeoutMs);
        } catch (InterruptedException e) {
            return false;
        }
        return answered.get();
    }

    /** Speech that must work when the Python core cannot: eSpeak first, the phone's
     *  synthesizer second - the core-mode order. */
    private void coreSpeak(String text) {
        try { Sounds.play("error"); } catch (Throwable ignored) {}
        if (espeakSpeak(text)) return;
        if (speech != null) speech.speak(text, true);
    }

    /** The phone's speech engine died and the restart did not bring it back. Say so with the
     *  voice that does not depend on it: a mute reader must never be silent about being mute. */
    private void onSpeechEngineLost(String why) {
        Log.e(TAG, "speech engine lost: " + why);
        final String text = getString(R.string.tts_lost);
        coreSpeech.execute(() -> {
            if (espeakSpeak(text)) return;
            main.post(() -> { try { Sounds.play("error"); } catch (Throwable ignored) {} });
        });
    }

    /** Leaves core mode: the Recovery screen's reboot. The core is probed first, so the
     *  reboot really happens only when the interpreter can answer; the frozen gate lifts
     *  and the full reader - add-ons, real synthesizer - starts again. */
    void exitCoreMode() {
        if (!NvdaPy.frozen() && !coreMode) return;
        new Thread(() -> {
            boolean ok = probeCore(20000);
            if (ok) {
                NvdaPy.unfreeze();
                coreMode = false;
                main.post(() -> {
                    try {
                        speech.start(this::onSpeechReady);
                        reloadSettings();
                        restartAddons();
                        Sounds.play("start");
                        speak(getString(R.string.wd_recovered), false);
                    } catch (Throwable t) { Log.w(TAG, "exitCoreMode", t); }
                });
            } else {
                main.post(() -> coreSpeak(getString(R.string.wd_still_frozen)));
            }
        }).start();
    }

    /** Removes one add-on on disk, without Python: what Recovery does in core mode. The
     *  folder goes, and the disabled/failed state entries go with it. */
    static boolean removeAddonOnDisk(Context c, String name) {
        if (name == null || name.isEmpty() || name.contains("/")) return false;
        java.io.File addon = new java.io.File(Addons.dir(c), name);
        boolean gone = !addon.exists();
        try {
            java.io.File stateFile = new java.io.File(Addons.dir(c), ".state.json");
            String json = "";
            try (java.io.FileInputStream in = new java.io.FileInputStream(stateFile);
                 java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream()) {
                byte[] buf = new byte[8192];
                int n;
                while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                json = out.toString("UTF-8");
            } catch (Exception ignored) { }
            org.json.JSONObject state = new org.json.JSONObject(json.isEmpty() ? "{}" : json);
            org.json.JSONArray dis = state.optJSONArray("disabled");
            if (dis != null) {
                for (int i = dis.length() - 1; i >= 0; i--) {
                    if (name.equals(dis.optString(i))) dis.remove(i);
                }
                state.put("disabled", dis);
            }
            org.json.JSONObject failed = state.optJSONObject("failed");
            if (failed != null) failed.remove(name);
            try (java.io.FileOutputStream out = new java.io.FileOutputStream(stateFile)) {
                out.write(state.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8));
            }
        } catch (Throwable t) {
            Log.w(TAG, "removeAddonOnDisk state", t);
        }
        deleteTree(addon);
        return gone || !addon.exists();
    }

    private static void deleteTree(java.io.File f) {
        if (f == null || !f.exists()) return;
        if (f.isDirectory()) {
            java.io.File[] kids = f.listFiles();
            if (kids != null) for (java.io.File k : kids) deleteTree(k);
        }
        //noinspection ResultOfMethodCallIgnored
        f.delete();
    }

    private volatile long lastUnlockHandled = 0;

    private void onUserUnlocked() {
        long now = android.os.SystemClock.elapsedRealtime();
        if (now - lastUnlockHandled < 8000) return; // USER_UNLOCKED and BOOT_COMPLETED both arrive
        lastUnlockHandled = now;
        new Thread(() -> {
            // Settings and add-ons from an older build move to the new storage now.
            NvidiatorApp.migrateIfUnlocked(getApplicationContext());
            boolean ok = NvdaPy.ready() || NvdaPy.ensure(NvidiatorService.this);
            if (!ok) return;
            coreMode = false;
            main.post(() -> {
                try {
                    // The direct-boot voices are finished: the full reader has its own
                    // synthesizer again, and the engine that only existed for the lock screen
                    // is dropped rather than left running.
                    coreSpeech.execute(() -> {
                        releaseBootEngine();
                        bootVoice.reset();
                    });
                    // The synthesizer can start now that /data is decrypted; rebuild speech
                    // so it answers immediately, not only on the next settings change.
                    speech.start(this::onSpeechReady);
                    reloadSettings();
                    // The real preferences are readable now: the sleep list loaded at start was
                    // empty if the phone was still locked then.
                    loadSleepingApps();
                    pyThread.execute(() -> {
                        // Add-ons that were skipped at the lock screen load now. They were
                        // not turned off, so they come back with their saved settings.
                        JSONArray failed = Addons.started() ? Addons.restart() : Addons.start(this, false);
                        main.post(() -> reportAddonFailures(failed));
                    });
                    nvdaFolderScanSoon();
                    Sounds.play("start");
                    speak(getString(R.string.python_ready), false);
                } catch (Throwable t) { Log.w(TAG, "unlocked", t); }
            });
        }).start();
    }

    private void nvdaFolderScanSoon() {
        main.postDelayed(() -> { try { nvdaFolderScan(); } catch (Throwable ignored) { } }, 1500);
    }

    /** From BootReceiver: the phone finished booting but is still locked. */
    void onLockedBoot() {
        Log.i(TAG, "locked boot completed; python ready=" + NvdaPy.ready());
        if (!NvdaPy.ready()) new Thread(() -> NvdaPy.ensure(NvidiatorService.this)).start();
    }

    /** From BootReceiver: user storage is open now. */
    void onUserUnlockedPublic() {
        if (!lockedNow()) onUserUnlocked();
    }

    // ---- direct-boot speech: the phone's engine first, the bundled voice second --------------
    //
    // Before the first unlock the phone's engine cannot start: its data is still encrypted. The
    // reader is meant to be talking at the boot screen anyway, so phrases are routed to the
    // bundled voice while the phone's engine comes up, and all of it runs on coreSpeech:
    // building an engine, unpacking eSpeak's data and the ctypes call behind it all block, and
    // the thread that draws the screen and reads touch is not the one that should wait for them.

    /** Which voice a phrase goes to, and whether the phone's engine has been ruled out.
     *  DirectBootVoice holds the rules and the bugs they came from. */
    private final DirectBootVoice bootVoice = new DirectBootVoice();
    private volatile android.speech.tts.TextToSpeech bootTts = null;
    /** The engine is being built, or is expected to answer: false once it is answered or dropped. */
    private volatile boolean bootEngineStarting = false;
    /** Its init callback has arrived, or its time ran out: a late answer changes nothing. */
    private boolean bootEngineAnswered = false;
    /** How long the engine gets to answer before the bundled voice takes over. At the lock
     *  screen it cannot start at all, so this only has to outlast a quick refusal, and a
     *  phrase held for longer than this would be a phrase nobody hears. */
    private static final long BOOT_ENGINE_TIMEOUT_MS = 3000;

    /** Direct-boot speech. Runs on coreSpeech, never on the main thread. False only when no
     *  voice could speak the phrase at all. */
    private boolean speakDirectBoot(String text) {
        DirectBootVoice.Voice v = bootVoice.phrase(text);
        if (v == DirectBootVoice.Voice.HOLD) {
            startBootEngine();
            return true;
        }
        if (v == DirectBootVoice.Voice.PHONE) {
            if (speakOnBootEngine(text)) return true;
            // It answered its init callback and then refused a phrase: that is a dead engine.
            bootVoice.phoneRefused();
        }
        return speakBundled(java.util.Collections.singletonList(text));
    }

    /** Speaks phrases with the bundled voice, in order. When no voice can speak them the user
     *  gets the tone that means "focus moved, but there is no speech" rather than silence. */
    private boolean speakBundled(java.util.List<String> phrases) {
        boolean spoke = false;
        for (String p : phrases) spoke |= espeakSpeak(p);
        if (!spoke && !phrases.isEmpty()) Tones.beep(2600, 40, 60, 60);
        return spoke;
    }

    /** Starts the phone's engine once. Its init callback decides where the held phrases go. */
    private void startBootEngine() {
        if (bootEngineStarting || bootTts != null) return;
        bootEngineStarting = true;
        bootEngineAnswered = false;
        // An engine that never answers must not leave every phrase held for ever.
        main.postDelayed(() -> {
            if (!bootEngineStarting) return;
            coreSpeech.execute(() -> {
                if (!bootEngineStarting) return;
                Log.i(TAG, "boot engine did not answer; the bundled voice speaks instead");
                onBootEngineInit(android.speech.tts.TextToSpeech.ERROR);
            });
        }, BOOT_ENGINE_TIMEOUT_MS);
        // Built on the main thread, which is where the engine's own handler lives; the answer is
        // handled on coreSpeech, so no phrase and no unpacking happens where the screen is drawn.
        main.post(() -> {
            if (!bootEngineStarting) return;
            android.speech.tts.TextToSpeech t;
            try {
                t = new android.speech.tts.TextToSpeech(this,
                        status -> coreSpeech.execute(() -> onBootEngineInit(status)));
            } catch (Throwable x) {
                Log.w(TAG, "boot engine", x);
                coreSpeech.execute(() -> onBootEngineInit(android.speech.tts.TextToSpeech.ERROR));
                return;
            }
            if (!bootEngineStarting) {
                // Dropped while it was being built: the full reader is back.
                try { t.shutdown(); } catch (Throwable ignored) { }
                return;
            }
            bootTts = t;
        });
    }

    /** The phone's engine answered its init callback. Runs on coreSpeech: the held phrases are
     *  spoken here, so nothing that blocks lands on the thread that drew them. */
    private void onBootEngineInit(int status) {
        if (bootEngineAnswered) return;
        bootEngineAnswered = true;
        boolean ok = status == android.speech.tts.TextToSpeech.SUCCESS;
        bootEngineStarting = false;
        if (!ok) {
            Log.i(TAG, "boot engine did not start; the bundled voice speaks instead");
            releaseBootEngine();
        }
        DirectBootVoice.Voice v = bootVoice.phoneInit(ok);
        java.util.List<String> held = bootVoice.takeHeld();
        if (held.isEmpty()) return;
        if (v == DirectBootVoice.Voice.PHONE) {
            for (int i = 0; i < held.size(); i++) {
                if (speakOnBootEngine(held.get(i))) continue;
                bootVoice.phoneRefused();
                speakBundled(held.subList(i + 1, held.size()));
                return;
            }
            return;
        }
        speakBundled(held);
    }

    /** One phrase on the phone's engine. False means it refused, which means it is dead: an
     *  engine that has answered its init callback does not refuse a phrase. */
    private boolean speakOnBootEngine(String text) {
        android.speech.tts.TextToSpeech t = bootTts;
        if (t == null) return false;
        try {
            return t.speak(text, android.speech.tts.TextToSpeech.QUEUE_ADD, null, "boot")
                    == android.speech.tts.TextToSpeech.SUCCESS;
        } catch (Throwable x) {
            return false;
        }
    }

    /** Drops the direct-boot engine: the full reader has its own one again, or this one never
     *  started. Runs on coreSpeech. */
    private void releaseBootEngine() {
        bootEngineStarting = false;
        bootEngineAnswered = true;
        android.speech.tts.TextToSpeech t = bootTts;
        bootTts = null;
        if (t == null) return;
        try { t.stop(); t.shutdown(); } catch (Throwable ignored) { }
    }

    /** Bundled eSpeak NG, driven through ctypes from Python. Its voice data lives in
     *  the device-protected storage (readable before the first unlock) and its library
     *  ships in the APK, so a locked device can talk through it. */
    private static volatile boolean espeakNativeLoaded = false;

    /** Preload bundled eSpeak NG native libraries via Android's linker so ctypes always finds them. */
    private static void ensureEspeakNativeLoaded() {
        if (espeakNativeLoaded) return;
        synchronized (NvidiatorService.class) {
            if (espeakNativeLoaded) return;
            for (String lib : new String[]{"c++_shared", "pcaudio", "espeak-ng"}) {
                try { System.loadLibrary(lib); } catch (Throwable ignored) { }
            }
            espeakNativeLoaded = true;
        }
    }

    private Object espeakLock = new Object();
    private com.chaquo.python.PyObject espeakPy = null;
    /** The bundled voice's start failed for good: only a failure the Python core could have
     *  answered is a verdict on the voice, so a failure before the core is up is retried. */
    private boolean espeakDead = false;

    private boolean espeakSpeak(String text) {
        ensureEspeakNativeLoaded();
        synchronized (espeakLock) {
            if (espeakDead) return false;
            if (espeakPy == null) {
                boolean ok = false;
                try {
                    android.content.Context dp = android.os.Build.VERSION.SDK_INT >= 24
                            ? createDeviceProtectedStorageContext() : this;
                    java.io.File data = ensureEspeakData(dp);
                    if (data != null) {
                        espeakPy = NvdaPy.module("nvidiator.espeakBridge");
                        ok = espeakPy != null;
                        if (ok) espeakDataDir = data.getAbsolutePath();
                    }
                } catch (Throwable t) {
                    Log.w(TAG, "espeak init", t);
                }
                if (!ok) {
                    // Before the unlock the core may not have started, so the module cannot be
                    // imported yet; that says nothing about the voice and it is tried again.
                    if (DirectBootVoice.bundledVoiceRuledOut(NvdaPy.ready())) espeakDead = true;
                    return false;
                }
            }
            if (espeakPy == null || espeakDataDir == null) return false;
            try {
                // The reader's own settings ride along: rate, pitch, volume, symbol level
                // (punctuation) and language, so eSpeak sounds like the reader is set to.
                Object r = espeakPy.callAttr("speak", text, espeakDataDir,
                        getApplicationInfo().nativeLibraryDir,
                        Prefs.i(this, Prefs.RATE, 50),
                        Prefs.i(this, Prefs.PITCH, 50),
                        Prefs.i(this, Prefs.VOLUME, 100),
                        Prefs.symbolLevel(this),
                        Prefs.s(this, "voice", "").isEmpty() ? (Prefs.s(this, Prefs.LANGUAGE, "en") + "+max") : Prefs.s(this, "voice", "en+max"));
                return Boolean.TRUE.equals(r);
            } catch (Throwable t) {
                return false;
            }
        }
    }

    private String espeakDataDir = null;

    /** Unpacks the eSpeak voice data into device-protected storage, once. */
    private java.io.File ensureEspeakData(android.content.Context dp) {
        try {
            java.io.File dir = new java.io.File(dp.getFilesDir(), "espeak-ng-data");
            java.io.File marker = new java.io.File(dir, "version");
            if (marker.isFile()) return dir;
            java.io.File zip = new java.io.File(dp.getFilesDir(), "espeak-ng-data.zip");
            try (java.io.InputStream in = getAssets().open("espeak-ng-data.zip");
                 java.io.FileOutputStream fo = new java.io.FileOutputStream(zip)) {
                byte[] buf = new byte[65536];
                int r;
                while ((r = in.read(buf)) > 0) fo.write(buf, 0, r);
            }
            dir.mkdirs();
            java.util.zip.ZipInputStream z = new java.util.zip.ZipInputStream(new java.io.BufferedInputStream(new java.io.FileInputStream(zip)));
            byte[] buf = new byte[65536];
            java.util.zip.ZipEntry e;
            while ((e = z.getNextEntry()) != null) {
                java.io.File out = new java.io.File(dir, e.getName());
                if (e.isDirectory()) { out.mkdirs(); continue; }
                out.getParentFile().mkdirs();
                try (java.io.FileOutputStream fo = new java.io.FileOutputStream(out)) {
                    int r;
                    while ((r = z.read(buf)) > 0) fo.write(buf, 0, r);
                }
            }
            z.close();
            zip.delete();
            try (java.io.FileOutputStream fo = new java.io.FileOutputStream(marker)) {
                fo.write((byte) '1');
            }
            return dir;
        } catch (Throwable t) {
            Log.w(TAG, "espeak data", t);
            return null;
        }
    }

    /** The braille tables, unpacked from the asset on first use. Null when they cannot be read:
     *  braille is optional, so a phone that cannot unpack them still reads aloud. */
    private java.io.File ensureLouisTables(android.content.Context dp) {
        try {
            java.io.File dir = new java.io.File(dp.getFilesDir(), "liblouis-tables");
            java.io.File marker = new java.io.File(dir, "version");
            if (marker.isFile()) return dir;
            java.io.File zip = new java.io.File(dp.getFilesDir(), "liblouis-tables.zip");
            try (java.io.InputStream in = getAssets().open("liblouis-tables.zip");
                 java.io.FileOutputStream fo = new java.io.FileOutputStream(zip)) {
                byte[] buf = new byte[65536];
                int r;
                while ((r = in.read(buf)) > 0) fo.write(buf, 0, r);
            }
            dir.mkdirs();
            java.util.zip.ZipInputStream z = new java.util.zip.ZipInputStream(new java.io.BufferedInputStream(new java.io.FileInputStream(zip)));
            byte[] buf = new byte[65536];
            java.util.zip.ZipEntry e;
            while ((e = z.getNextEntry()) != null) {
                java.io.File out = new java.io.File(dir, e.getName());
                if (e.isDirectory()) { out.mkdirs(); continue; }
                out.getParentFile().mkdirs();
                try (java.io.FileOutputStream fo = new java.io.FileOutputStream(out)) {
                    int r;
                    while ((r = z.read(buf)) > 0) fo.write(buf, 0, r);
                }
            }
            z.close();
            zip.delete();
            try (java.io.FileOutputStream fo = new java.io.FileOutputStream(marker)) {
                fo.write((byte) '1');
            }
            return dir;
        } catch (Throwable t) {
            Log.w(TAG, "braille tables", t);
            return null;
        }
    }

    /** Where liblouis and its tables are, for nvidiator.louis. "" when this build has no braille. */
    public String pyLouisDirs() {
        try {
            java.io.File dir = ensureLouisTables(getApplicationContext());
            if (dir == null) return "";
            return "{\"tablesDir\":" + org.json.JSONObject.quote(dir.getAbsolutePath())
                    + ",\"libDir\":" + org.json.JSONObject.quote(getApplicationInfo().nativeLibraryDir) + "}";
        } catch (Throwable t) {
            Log.w(TAG, "pyLouisDirs", t);
            return "";
        }
    }

    /** True while the user data partition is still encrypted (before the first unlock). */
    private boolean lockedNow() {
        try {
            return !((UserManager) getSystemService(USER_SERVICE)).isUserUnlocked();
        } catch (Throwable t) {
            return false;
        }
    }

    // ---- volume keys: announce the level, and adjust NVDA's own stream while a finger holds ----

    // ---- the volume the user set stays (2.2) ---------------------------------------------------
    // Cause found in the code: nothing in the app keeps the level. Two things could undo it.
    // (1) Audio ducking saved the music level when speech began and wrote that old level back
    // when speech ended, so a level the user set in between was overwritten (now fixed in
    // Speech.java: the old level is written back only if nobody changed it meanwhile).
    // (2) On a window change the phone can reset the stream the reader speaks on. The level the
    // user set is remembered here, and if the stream falls to its minimum after a window
    // change, with no volume key pressed, the remembered level is put back.
    private volatile long lastVolumeKeyTime = 0;
    private int guardStream = -1, guardLevel = -1;

    private void rememberVolume() {
        try {
            AudioManager am = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
            guardStream = streamFor();
            guardLevel = am.getStreamVolume(guardStream);
        } catch (Throwable ignored) { }
    }

    // 2.5: the window-change volume 'put back' code is gone. Nothing in the app writes the
    // media volume any more; only the phone's volume keys and settings do.


    // ---- sliders (2.2) -------------------------------------------------------------------------
    // B. Swipe up/down on a focused slider. Root cause of "nothing happens": the reader only
    // handled sliders that belong to its own add-on forms. In every other app the swipe was
    // sent to the normal swipe command (move to the next or previous item), never to the
    // slider. Now, when the navigator is on a slider or seek bar, the swipe changes its value
    // with the slider's own accessibility action (set progress, else scroll forward or back)
    // and the new value is spoken.

    private static boolean isAdjustable(AccessibilityNodeInfo n) {
        if (n == null || n.getRangeInfo() == null) return false;
        return Nodes.hasAction(n, AccessibilityNodeInfo.AccessibilityAction.ACTION_SET_PROGRESS)
                || Nodes.hasAction(n, AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_FORWARD)
                || Nodes.hasAction(n, AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_BACKWARD);
    }

    private static int rangePercent(AccessibilityNodeInfo n) {
        AccessibilityNodeInfo.RangeInfo ri = n.getRangeInfo();
        if (ri == null) return -1;
        double span = ri.getMax() - ri.getMin();
        if (span <= 0) return -1;
        return (int) Math.round((ri.getCurrent() - ri.getMin()) * 100.0 / span);
    }

    private boolean adjustFocusedRange(boolean up) {
        final AccessibilityNodeInfo n = navigator;
        if (n == null || !n.refresh() || !isAdjustable(n)) return false;
        AccessibilityNodeInfo.RangeInfo ri = n.getRangeInfo();
        double span = ri.getMax() - ri.getMin();
        boolean done = false;
        // The slider's own step first (scroll forward and back is what its app uses for it).
        if (up && Nodes.hasAction(n, AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_FORWARD))
            done = n.performAction(AccessibilityNodeInfo.ACTION_SCROLL_FORWARD);
        else if (!up && Nodes.hasAction(n, AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_BACKWARD))
            done = n.performAction(AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD);
        if (!done && Nodes.hasAction(n, AccessibilityNodeInfo.AccessibilityAction.ACTION_SET_PROGRESS)) {
            double step = ri.getType() == AccessibilityNodeInfo.RangeInfo.RANGE_TYPE_INT && span >= 1
                    ? Math.max(1, Math.round(span / 20.0)) : span / 20.0;
            double v = Math.max(ri.getMin(), Math.min(ri.getMax(), ri.getCurrent() + (up ? step : -step)));
            Bundle b = new Bundle();
            b.putFloat(AccessibilityNodeInfo.ACTION_ARGUMENT_PROGRESS_VALUE, (float) v);
            done = n.performAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_SET_PROGRESS.getId(), b);
        }
        if (!done) {
            speak(getString(up ? R.string.slider_at_top : R.string.slider_at_bottom), true);
            return true;
        }
        main.postDelayed(() -> speakRangeValue(n, false), 200);
        return true;
    }

    private void speakRangeValue(AccessibilityNodeInfo n, boolean withSet) {
        try {
            if (n == null || !n.refresh()) return;
            CharSequence sd = Build.VERSION.SDK_INT >= 30 ? n.getStateDescription() : null;
            int pct = rangePercent(n);
            String t = (sd != null && sd.length() > 0) ? sd.toString()
                    : (pct >= 0 ? getString(R.string.slider_percent_fmt, pct) : "");
            if (t.isEmpty()) return;
            lastStateSpoken = n.hashCode() + "|" + t;
            speak(withSet ? getString(R.string.slider_set_fmt, t) : t, true);
        } catch (Throwable ignored) { }
    }

    // C. Long press a slider, drag, release. Needs Android 14 (API 34) or newer: that is the
    // first Android that lets a reader see the finger's position while touch exploration is on.
    // While the finger is dragging, the percentage under it is spoken (a preview). When the
    // finger lifts, that percentage becomes the slider's value.
    private volatile boolean sliderDragging = false;
    private float sdX0, sdY0;
    private AccessibilityNodeInfo sdNode;
    private final android.graphics.Rect sdBounds = new android.graphics.Rect();
    private boolean sdHorizontal;
    private int sdPct = -1, sdSpokenPct = -1;
    private long sdSpokeAt = 0;
    private final Runnable sdHold = this::sliderLongPress;

    @Override
    public void onMotionEvent(android.view.MotionEvent ev) {
        try {
            if (ev == null || (ev.getSource() & android.view.InputDevice.SOURCE_TOUCHSCREEN) == 0) return;
            switch (ev.getActionMasked()) {
                case android.view.MotionEvent.ACTION_DOWN:
                    sdX0 = ev.getRawX(); sdY0 = ev.getRawY();
                    main.removeCallbacks(sdHold);
                    main.postDelayed(sdHold, 700);
                    break;
                case android.view.MotionEvent.ACTION_MOVE:
                    if (sliderDragging) sliderMove(ev.getRawX(), ev.getRawY());
                    else if (Math.hypot(ev.getRawX() - sdX0, ev.getRawY() - sdY0)
                            > 24 * getResources().getDisplayMetrics().density) main.removeCallbacks(sdHold);
                    break;
                case android.view.MotionEvent.ACTION_POINTER_DOWN:
                    main.removeCallbacks(sdHold);
                    if (sliderDragging) sliderEnd(false, ev.getRawX(), ev.getRawY());
                    break;
                case android.view.MotionEvent.ACTION_UP:
                    main.removeCallbacks(sdHold);
                    if (sliderDragging) sliderEnd(true, ev.getRawX(), ev.getRawY());
                    break;
                case android.view.MotionEvent.ACTION_CANCEL:
                    main.removeCallbacks(sdHold);
                    if (sliderDragging) sliderEnd(false, ev.getRawX(), ev.getRawY());
                    break;
                default: break;
            }
        } catch (Throwable t) {
            Log.w(TAG, "onMotionEvent", t);
        }
    }

    private AccessibilityNodeInfo sliderAt(AccessibilityNodeInfo n, int x, int y, int depth) {
        if (n == null || depth > 40) return null;
        android.graphics.Rect r = new android.graphics.Rect();
        n.getBoundsInScreen(r);
        if (!r.contains(x, y) && depth > 0 && n.getChildCount() == 0) return null;
        AccessibilityNodeInfo best = null;
        for (int i = 0; i < n.getChildCount(); i++) {
            AccessibilityNodeInfo c = n.getChild(i);
            if (c == null || !c.isVisibleToUser()) continue;
            AccessibilityNodeInfo f = sliderAt(c, x, y, depth + 1);
            if (f != null) best = f;
        }
        if (best != null) return best;
        if (r.contains(x, y) && isAdjustable(n) && n.isVisibleToUser()) return n;
        return null;
    }

    private void sliderLongPress() {
        try {
            int x = Math.round(sdX0), y = Math.round(sdY0);
            AccessibilityNodeInfo found = null;
            for (AccessibilityWindowInfo w : getWindows()) {
                AccessibilityNodeInfo root = w.getRoot();
                if (root == null) continue;
                found = sliderAt(root, x, y, 0);
                if (found != null) break;
            }
            if (found == null) return;
            sdNode = found;
            found.getBoundsInScreen(sdBounds);
            sdHorizontal = sdBounds.width() >= sdBounds.height();
            sdPct = rangePercent(found);
            sdSpokenPct = -1;
            sliderDragging = true;
            try {
                android.os.Vibrator v = (android.os.Vibrator) getSystemService(Context.VIBRATOR_SERVICE);
                if (v != null) v.vibrate(40);
            } catch (Throwable ignored) { }
            speak(sdPct >= 0
                    ? getString(R.string.slider_now_fmt, getString(R.string.slider_percent_fmt, sdPct))
                    : getString(R.string.slider_hint), true);
        } catch (Throwable t) {
            Log.w(TAG, "sliderLongPress", t);
        }
    }

    private int sliderPercentAt(float x, float y) {
        float frac;
        if (sdHorizontal) {
            frac = (x - sdBounds.left) / Math.max(1f, sdBounds.width());
            if (getResources().getConfiguration().getLayoutDirection() == android.view.View.LAYOUT_DIRECTION_RTL) frac = 1f - frac;
        } else {
            frac = (sdBounds.bottom - y) / Math.max(1f, sdBounds.height());   // bottom is the minimum
        }
        return Math.round(Math.max(0f, Math.min(1f, frac)) * 100f);
    }

    private void sliderMove(float x, float y) {
        int pct = sliderPercentAt(x, y);
        sdPct = pct;
        long now = SystemClock.uptimeMillis();
        if (pct != sdSpokenPct && now - sdSpokeAt >= 70) {
            sdSpokenPct = pct;
            sdSpokeAt = now;
            speak(getString(R.string.slider_percent_fmt, pct), true);
        }
    }

    private void sliderEnd(boolean apply, float x, float y) {
        sliderDragging = false;
        final AccessibilityNodeInfo n = sdNode;
        sdNode = null;
        if (!apply || n == null) { speak(getString(R.string.slider_cancelled), true); return; }
        try {
            int pct = sliderPercentAt(x, y);
            if (!n.refresh()) return;
            AccessibilityNodeInfo.RangeInfo ri = n.getRangeInfo();
            if (ri == null || !Nodes.hasAction(n, AccessibilityNodeInfo.AccessibilityAction.ACTION_SET_PROGRESS)) {
                speak(getString(R.string.slider_cannot_drag), true);
                return;
            }
            double v = ri.getMin() + (ri.getMax() - ri.getMin()) * pct / 100.0;
            if (ri.getType() == AccessibilityNodeInfo.RangeInfo.RANGE_TYPE_INT) v = Math.round(v);
            Bundle b = new Bundle();
            b.putFloat(AccessibilityNodeInfo.ACTION_ARGUMENT_PROGRESS_VALUE, (float) v);
            boolean ok = n.performAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_SET_PROGRESS.getId(), b);
            if (!ok) { speak(getString(R.string.slider_rejected), true); return; }
            main.postDelayed(() -> speakRangeValue(n, true), 250);
        } catch (Throwable t) {
            Log.w(TAG, "sliderEnd", t);
        }
    }

    private int streamFor() {
        // The accessibility stream is NVDA's own volume (checked by default); media volume
        // otherwise, so the user can turn the reader down without touching system speech.
        return Prefs.b(this, "accessibilityStream", true)
                ? AudioManager.STREAM_ACCESSIBILITY : AudioManager.STREAM_MUSIC;
    }

    private void announceVolume() {
        rememberVolume();
        try {
            AudioManager am = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
            int stream = streamFor();
            int cur = am.getStreamVolume(stream);
            int max = am.getStreamMaxVolume(stream);
            int pct = max > 0 ? Math.round(cur * 100f / max) : 0;
            speak(String.format(getString(R.string.volume_percent_fmt), pct), false);
        } catch (Throwable t) { Log.w(TAG, "announceVolume", t); }
    }

    private volatile String lastClip = "";
    private volatile java.util.concurrent.CountDownLatch clipboardLatch = null;

    public String pyGetClip() {
        final String[] direct = new String[]{null};
        Runnable readTask = () -> {
            try {
                ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
                if (cm != null && cm.hasPrimaryClip()) {
                    ClipData c = cm.getPrimaryClip();
                    if (c != null && c.getItemCount() > 0) {
                        CharSequence t = c.getItemAt(0).coerceToText(this);
                        if (t != null && !t.toString().isEmpty()) {
                            lastClip = t.toString();
                            direct[0] = lastClip;
                        }
                    }
                }
            } catch (Throwable t) { Log.w(TAG, "pyGetClip", t); }
        };
        if (android.os.Looper.myLooper() == android.os.Looper.getMainLooper()) {
            readTask.run();
        } else {
            java.util.concurrent.CountDownLatch l = new java.util.concurrent.CountDownLatch(1);
            main.post(() -> { try { readTask.run(); } finally { l.countDown(); } });
            try { l.await(800, java.util.concurrent.TimeUnit.MILLISECONDS); } catch (InterruptedException ignored) {}
        }
        if (direct[0] != null) return direct[0];
        if (!lastClip.isEmpty()) return lastClip;
        try {
            java.util.concurrent.CountDownLatch latch = new java.util.concurrent.CountDownLatch(1);
            clipboardLatch = latch;
            Intent i = new Intent(this, ClipboardActivity.class);
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_NO_ANIMATION);
            i.putExtra("mirror", true);
            startActivity(i);
            latch.await(600, java.util.concurrent.TimeUnit.MILLISECONDS);
        } catch (Throwable t) { Log.w(TAG, "clip mirror", t); }
        return lastClip;
    }

    public boolean pyCopyToClip(String text) {
        final String v = text == null ? "" : text;
        lastClip = v;
        final boolean[] ok = new boolean[]{false};
        Runnable writeTask = () -> {
            try {
                ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
                if (cm != null) {
                    cm.setPrimaryClip(ClipData.newPlainText("NVDA", v));
                    ok[0] = true;
                }
            } catch (Throwable t) { Log.w(TAG, "pyCopyToClip", t); }
        };
        if (android.os.Looper.myLooper() == android.os.Looper.getMainLooper()) {
            writeTask.run();
        } else {
            java.util.concurrent.CountDownLatch l = new java.util.concurrent.CountDownLatch(1);
            main.post(() -> { try { writeTask.run(); } finally { l.countDown(); } });
            try { l.await(800, java.util.concurrent.TimeUnit.MILLISECONDS); } catch (InterruptedException ignored) {}
        }
        return ok[0];
    }

    /** The mirror: the last clipboard text this app wrote or saw. It is what background
     *  reads fall back to on Android 10+. */

    /** ClipboardActivity calls this with what it read while it had focus. */
    public void clipboardMirrored(CharSequence text) {
        lastClip = text == null ? "" : text.toString();
        java.util.concurrent.CountDownLatch l = clipboardLatch;
        clipboardLatch = null;
        if (l != null) l.countDown();
    }

    public void reloadSettings() {
        boolean mediaNow = !Prefs.b(this, "accessibilityStream", true);
        if (mediaNow != Tones.mediaStream || mediaNow != Sounds.mediaStream) {
            Tones.mediaStream = mediaNow;
            Sounds.mediaStream = mediaNow;
            try { Sounds.reinit(this); } catch (Throwable ignored) {}
        }
        main.post(() -> {
            NvdaPy.applyConfig(this);
            if (speech != null) speech.applyVoice();
        });
    }

    public void restartSpeech() {
        main.post(() -> { if (speech != null) speech.restart(); });
    }

    public void setLanguage(String lang) {
        starText = null;
        pyThread.execute(() -> NvdaPy.setLanguage(this, lang));
    }

    static String flattenServices(String s) { return TextUtils.isEmpty(s) ? "" : s; }

    static ComponentName self(Context c) { return new ComponentName(c, NvidiatorService.class); }

    static boolean hasSecureSettings(Context c) {
        return c.checkSelfPermission("android.permission.WRITE_SECURE_SETTINGS") == PackageManager.PERMISSION_GRANTED;
    }

    static String enabledServices(Context c) {
        return flattenServices(Settings.Secure.getString(c.getContentResolver(), Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES));
    }
}
