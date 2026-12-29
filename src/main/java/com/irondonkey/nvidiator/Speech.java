// Nvidiator Android: speech output. Replaces NVDA's synth drivers (SAPI 5, OneCore, eSpeak)
// with Android's TextToSpeech API, so it speaks with whichever engine the phone uses.
// Speech modes (talk, beeps, off) and the symbol level work as in NVDA.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.content.Context;
import android.media.AudioAttributes;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.util.Log;

import java.util.ArrayList;
import java.util.List;

public final class Speech {
    public interface UtteranceCallback { void onStart(String id); void onDone(String id); }

    /** Told when the speech engine has stopped answering and could not be brought back. */
    public interface EngineFailure { void onLost(String reason); }

    private final Context ctx;
    private final Handler main = new Handler(Looper.getMainLooper());
    private TextToSpeech tts;
    private volatile boolean ready = false;
    /** True from the moment an engine is asked to start until it answers, either way. The speech
     *  safety net waits for that answer rather than reading a start that is still in flight as a
     *  failure; see SpeechNet. */
    private volatile boolean starting = false;
    /** Real audio ducking: while NVDA speaks, other audio gets quieter, and comes back
     *  when the utterance ends. Toggled from Advanced settings. */
    private volatile boolean ducking = false;
    private volatile boolean failed = false;
    private final PendingSpeech pending = new PendingSpeech();
    private UtteranceCallback callback;
    private EngineFailure failureHandler;
    private int counter = 0;
    private Runnable onReady;
    /** Decides when a failing engine is restarted, and when the user is told. */
    private final SpeechWatch watch = new SpeechWatch();
    /** How long a restarted engine gets to come back before the user is told it is gone. */
    private static final long RESTART_GRACE_MS = 5000;
    private volatile boolean restarting = false;

    public Speech(Context c) { ctx = c.getApplicationContext(); }

    public boolean ready() { return ready; }
    public boolean failed() { return failed; }
    public boolean starting() { return starting; }

    public void setCallback(UtteranceCallback cb) { callback = cb; }

    public void setFailureHandler(EngineFailure h) { failureHandler = h; }

    /** The user's chosen voice, and what this session does when it dies. */
    private final VoiceFallback voice = new VoiceFallback();
    /** Set when the chosen engine just died and the user has not been told yet. */
    private boolean announceFallback = false;

    public void start(Runnable onReadyCb) {
        onReady = onReadyCb;
        starting = true;
        String engine = Prefs.s(ctx, Prefs.ENGINE, "");
        if (!engine.isEmpty()) voice.chose(engine);
        // A chosen engine that died this session is not asked again: the phone's own engine
        // speaks until the next start, which tries the user's choice again.
        if (voice.usingFallback()) engine = "";
        TextToSpeech.OnInitListener l = status -> main.post(() -> {
            starting = false;
            if (status == TextToSpeech.SUCCESS) {
                ready = true;
                // A start that answered is not a failure. A start that failed before the first
                // unlock left this set, and onSpeechReady then skipped the greeting, the ducking
                // and the touch exploration for the rest of the session.
                failed = false;
                restarting = false;
                watch.healthy();
                voice.healthy();
                if (announceFallback) {
                    announceFallback = false;
                    speakDirectAndroidTts(ctx.getString(R.string.voice_fell_back));
                }
                applyAudioRoute();
                tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                    @Override public void onStart(String id) { if (callback != null) main.post(() -> callback.onStart(id)); }
                    @Override public void onDone(String id) { if (callback != null) main.post(() -> callback.onDone(id)); }
                    @Override public void onError(String id) { engineFailed("the engine rejected a phrase"); if (callback != null) main.post(() -> callback.onDone(id)); }
                    @Override public void onError(String id, int errorCode) { engineFailed("the engine reported error " + errorCode); if (callback != null) main.post(() -> callback.onDone(id)); }
                });
                applyVoice();
                // Phrases that arrived while the engine was down: the stale ones are dropped
                // rather than spoken late in a burst, and the user hears that speech is back.
                PendingSpeech.Drain back = pending.drain(android.os.SystemClock.uptimeMillis());
                // Said first, and it flushes: the backlog that follows is what the user is
                // waiting for, and it should not have to queue behind a phrase about itself.
                if (back.dropped) speakDirectAndroidTts(ctx.getString(R.string.speech_back));
                for (PendingSpeech.Entry e : back.speak) speakRaw(e.text, e.interrupt, null);
                if (onReady != null) onReady.run();
            } else {
                failed = true;
                Log.e("Nvidiator", "TTS init failed: " + status);
                if (onReady != null) onReady.run();
            }
        });
        tts = engine.isEmpty() ? new TextToSpeech(ctx, l) : new TextToSpeech(ctx, l, engine);
    }

    /** True while this session speaks with the phone's engine because the chosen one did not
     *  come up. The preference itself is untouched. */
    public boolean usingFallback() { return voice.usingFallback(); }

    /** The engine named in the preferences never started. Keep the user's choice, use the
     *  phone's own engine for this session, and say one phrase about the change. */
    public void fallBackFromChosen() {
        String chosen = Prefs.s(ctx, Prefs.ENGINE, "");
        if (chosen.isEmpty()) return;
        voice.chose(chosen);
        if (voice.fellBack()) announceFallback = true;
        restart();
    }

    public void restart() {
        shutdown();
        ready = false;
        failed = false;
        start(null);
    }

    /** Sends speech to the Accessibility volume, or to the Media volume when the user turned
     *  that off, so the setting and the volume keys always agree. */
    private void applyAudioRoute() {
        if (tts == null) return;
        boolean accessibility = Prefs.b(ctx, "accessibilityStream", true);
        tts.setAudioAttributes(new AudioAttributes.Builder()
                .setUsage(accessibility ? AudioAttributes.USAGE_ASSISTANCE_ACCESSIBILITY : AudioAttributes.USAGE_MEDIA)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                .build());
    }


    /** Speaks directly through Android TextToSpeech without re-entering Python synthActive (used by OneCore/SAPI5 drivers). */
    public void speakDirectAndroidTts(String text) {
        if (text == null || text.trim().isEmpty()) return;
        main.post(() -> {
            if (!ready || tts == null) return;
            try {
                Bundle params = new Bundle();
                params.putFloat(TextToSpeech.Engine.KEY_PARAM_VOLUME, Prefs.volume(ctx) / 100f);
                tts.speak(text.trim(), TextToSpeech.QUEUE_FLUSH, params, "u" + (counter++));
            } catch (Throwable ignored) { }
        });
    }

    public void stopDirectAndroidTts() {
        main.post(() -> {
            if (ready && tts != null) {
                try { tts.stop(); } catch (Throwable ignored) { }
            }
        });
    }

    public void applyVoice() {
        if (!ready) return;
        applyAudioRoute();
        // NVDA's 0-100 scale: 50 is the engine's normal speed and pitch, each 25 steps doubles or halves the rate.
        float rate = (float) Math.pow(2.0, (Prefs.rate(ctx) - 50) / 25.0);
        // NVDA's rate boost: roughly triples the top speed, like OneCore and SAPI rate boost.
        if (Prefs.rateBoost(ctx)) rate *= 3f;
        float pitch = (float) Math.pow(2.0, (Prefs.pitch(ctx) - 50) / 50.0);
        tts.setSpeechRate(rate);
        tts.setPitch(pitch);
        String chosenVoice = Prefs.s(ctx, "voice", "");
        if (!chosenVoice.isEmpty()) {
            try {
                java.util.Set<android.speech.tts.Voice> vs = tts.getVoices();
                if (vs != null) {
                    for (android.speech.tts.Voice voice : vs) {
                        if (chosenVoice.equals(voice.getName())) {
                            tts.setVoice(voice);
                            break;
                        }
                    }
                }
            } catch (Throwable ignored) { }
        }
        float v = Prefs.volume(ctx) / 100f;
        // NVDA 2024.2+: "Volume of NVDA sounds", optionally following the voice volume.
        float sv = Prefs.soundVolume(ctx) / 100f;
        if (Prefs.soundVolumeFollows(ctx)) sv *= Math.max(0.2f, v);
        Tones.volume = sv;
        Sounds.volume = sv;
    }

    /** Set while the history itself is read out, so it does not add its own phrases again. */
    static volatile boolean keepOutOfHistory = false;

    /** Speaks text through NVDA's symbol processing, honouring the speech mode. */
    public void speak(String text, boolean interrupt) { speak(text, interrupt, null, true); }

    public void speak(String text, boolean interrupt, String utteranceId, boolean processSymbols) {
        if (text == null) return;
        text = text.trim();
        if (text.isEmpty()) return;
        if (!keepOutOfHistory && !SpeechViewerActivity.isForeground) SpeechHistory.add(text);
        String mode = Prefs.speechMode(ctx);
        if ("off".equals(mode)) return;
        if ("beeps".equals(mode)) {
            // NVDA's beeps speech mode: beepSpeechModePitch (10000 Hz) for 15 ms instead of speech.
            Tones.beep(10000, 15);
            if (utteranceId != null && callback != null) {
                final String id = utteranceId;
                main.postDelayed(() -> { callback.onStart(id); callback.onDone(id); }, 300);
            }
            return;
        }
        // 2.5: add-ons that change speech (speech dictionaries, speech filters) act here.
        if (Addons.started()) {
            String f = NvdaPy.filterSpeech(text);
            if (f != null && !f.trim().isEmpty()) text = f.trim();
        }
        if (processSymbols) {
            String p = NvdaPy.processSymbols(text, Prefs.symbolLevel(ctx));
            if (p != null && !p.trim().isEmpty()) text = p;
        }
        speakRaw(text, interrupt, utteranceId);
        duck();   // after the phrase: asking for audio focus can take 5 ms
    }

    // 2.5: audio ducking uses Android's own audio focus. ROOT CAUSE of the volume that kept
    // dropping: the old code read the global MUSIC volume and wrote a lower number back for each
    // speech, then wrote the old number back at the end. That changed the phone's real media
    // volume again and again, fought the volume keys, and left the volume low when the app was
    // killed in between. Now one AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK request is made when a
    // speech burst starts and it is given up when the burst ends. No volume is ever written.
    private android.media.AudioFocusRequest focusRequest;
    private boolean focusHeld = false;
    private final android.media.AudioManager.OnAudioFocusChangeListener focusListener = change -> { };

    private void duck() {
        if (!ducking || focusHeld) return;
        try {
            android.media.AudioManager am = (android.media.AudioManager)
                    ctx.getSystemService(Context.AUDIO_SERVICE);
            if (focusRequest == null) {
                focusRequest = new android.media.AudioFocusRequest.Builder(
                        android.media.AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK)
                        .setAudioAttributes(new android.media.AudioAttributes.Builder()
                                .setUsage(android.media.AudioAttributes.USAGE_ASSISTANCE_ACCESSIBILITY)
                                .setContentType(android.media.AudioAttributes.CONTENT_TYPE_SPEECH)
                                .build())
                        .setOnAudioFocusChangeListener(focusListener)
                        .setWillPauseWhenDucked(false)
                        .build();
            }
            focusHeld = am.requestAudioFocus(focusRequest) == android.media.AudioManager.AUDIOFOCUS_REQUEST_GRANTED;
        } catch (Throwable t) {
            focusHeld = false;
        }
    }

    private void unduck() {
        if (!focusHeld) return;
        try {
            android.media.AudioManager am = (android.media.AudioManager)
                    ctx.getSystemService(Context.AUDIO_SERVICE);
            if (focusRequest != null) am.abandonAudioFocusRequest(focusRequest);
        } catch (Throwable ignored) { }
        focusHeld = false;
    }

    boolean isDucked() { return focusHeld; }

    /** A volume key was pressed. Nothing to undo: the volume is never written by ducking. */
    void userChangedVolume() { }

    /** Toggled from Advanced settings (and read at startup). */
    public void setDucking(boolean on) {
        ducking = on;
        if (!on) unduck();
    }

    public boolean getDucking() {
        return ducking;
    }

    /** Restores the music volume only when no utterances are still queued. */
    public void unduckIfIdle() {
        try {
            if ((tts == null || !tts.isSpeaking()) && !synthBusy && synthQueue.isEmpty()) unduck();
        } catch (Throwable t) {
            unduck();
        }
    }

    /** NVDA's capital letter handling for one character: pitch change, "cap", and a beep. */
    public void speakCharacter(String c, String spoken, boolean interrupt) {
        if (spoken == null) spoken = c;
        boolean cap = c != null && c.length() == 1 && Character.isUpperCase(c.charAt(0));
        if (!cap) { speak(spoken, interrupt, null, false); return; }
        if (Prefs.beepCaps(ctx)) Tones.beep(2000, 50);   // NVDA's beepForCapitals: 2000 Hz, 50 ms
        if (Prefs.sayCap(ctx)) {
            String fmt = UiText.get(ctx, "capPrefix", "cap %s");
            spoken = fmt.contains("%s") ? fmt.replace("%s", spoken) : "cap " + spoken;
        }
        int change = Prefs.capPitch(ctx);
        if (!ready || change == 0 || !"talk".equals(Prefs.speechMode(ctx))) { speak(spoken, interrupt, null, false); return; }
        float base = (float) Math.pow(2.0, (Prefs.pitch(ctx) - 50) / 50.0);
        tts.setPitch(base * (1f + change / 100f));
        speak(spoken, interrupt, null, false);
        // TextToSpeech applies pitch per utterance when it is queued, so the normal pitch can come back now.
        tts.setPitch(base);
    }

    // ---- a synthesizer from an add-on (NVDA eSpeak and others), 2.2 ----------------------------
    // Before 2.2 only the probe phrase and add-on speech went to the chosen synthesizer. All the
    // reader's own speech still went to Android's engine, so the voice "switched back" after the
    // first word. Now every phrase is queued here and spoken, in order, by the chosen synthesizer.

    /** True while a Python synthesizer is chosen and working. Set by NvdaPy.selectSynth. */
    static volatile boolean synthActive = false;
    private final java.util.concurrent.LinkedBlockingQueue<Object[]> synthQueue = new java.util.concurrent.LinkedBlockingQueue<>();
    private volatile int synthGen = 0;
    private volatile boolean synthBusy = false;
    private Thread synthThread;
    private long lastSynthWarning = 0;

    private synchronized void ensureSynthThread() {
        if (synthThread != null && synthThread.isAlive()) return;
        synthThread = new Thread(() -> {
            while (true) {
                try {
                    Object[] job = synthQueue.take();
                    int gen = (Integer) job[2];
                    if (gen != synthGen) continue;          // cancelled before its turn
                    synthBusy = true;
                    String text = (String) job[0];
                    String id = (String) job[1];
                    if (id != null && callback != null) main.post(() -> callback.onStart(id));
                    String err = NvdaPy.synthSpeak(text);
                    if (err == null) err = "The voice did not answer.";
                    if (!err.isEmpty() && gen == synthGen) {
                        Log.w("NvidiatorSpeech", "Synthesizer failed, this phrase uses the phone voice: " + err);
                        final String reason = err;
                        main.post(() -> speakWithAndroid(text, reason));
                    }
                    if (id != null && callback != null) main.post(() -> callback.onDone(id));
                    synthBusy = synthQueue.size() > 0;
                    if (!synthBusy) main.post(this::unduckIfIdle);
                } catch (InterruptedException e) {
                    return;
                } catch (Throwable t) {
                    synthBusy = false;
                    Log.w("NvidiatorSpeech", "synth thread", t);
                }
            }
        }, "synth-speech");
        synthThread.setDaemon(true);
        synthThread.start();
    }

    /** One phrase the chosen voice could not say. It is said with the phone voice, and the
     *  reason is spoken (in simple words) at most once a minute. */
    private void speakWithAndroid(String text, String reason) {
        if (!ready) return;
        Bundle params = new Bundle();
        params.putFloat(TextToSpeech.Engine.KEY_PARAM_VOLUME, Prefs.volume(ctx) / 100f);
        long now = android.os.SystemClock.uptimeMillis();
        try {
            if (now - lastSynthWarning > 60000) {
                lastSynthWarning = now;
                tts.speak(ctx.getString(R.string.voice_problem_fmt, reason),
                        TextToSpeech.QUEUE_ADD, params, "u" + (counter++));
            }
            tts.speak(text, TextToSpeech.QUEUE_ADD, params, "u" + (counter++));
        } catch (Throwable t) {
            engineFailed("the phone voice refused to speak");
        }
    }

    // ---- a dead engine ------------------------------------------------------------------------
    //
    // Android text-to-speech engines do die in normal use: an update, a crash, memory pressure.
    // Before this, the throw from speak() was swallowed by the accessibility event handler, so
    // the reader went mute and nothing said so. Now a dead engine is restarted once, and if it
    // does not come back the user is told with the voice that does not depend on it.

    private void engineFailed(String why) {
        if (watch.failure(SystemClock.uptimeMillis()) != SpeechWatch.Action.RESTART) {
            Log.w("NvidiatorSpeech", "speech engine failed: " + why);
            return;
        }
        Log.w("NvidiatorSpeech", "speech engine failed twice: " + why + "; restarting it");
        main.post(this::recoverEngine);
    }

    private void recoverEngine() {
        if (restarting) return;
        restarting = true;
        // The chosen engine has died. It is not forgotten: the preference stays, this session
        // uses the phone's engine, and the user hears one phrase about it. Clearing the
        // preference here is what used to throw their choice away for good, without a word.
        if (voice.fellBack()) announceFallback = true;
        ready = false;
        failed = false;
        if (tts != null) {
            try { tts.stop(); tts.shutdown(); } catch (Throwable ignored) { }
            tts = null;
        }
        start(null);
        main.postDelayed(() -> {
            if (ready) return;
            restarting = false;
            if (watch.gaveUp() == SpeechWatch.Action.GIVE_UP && failureHandler != null) {
                failureHandler.onLost("the speech engine stopped working and did not come back");
            }
        }, RESTART_GRACE_MS);
    }

    // Stopping and adding go through one thread, so a new phrase never meets the stop meant
    // for the phrase before it, and the main thread never waits for the engine.
    private final java.util.concurrent.ExecutorService synthOrder = java.util.concurrent.Executors.newSingleThreadExecutor();

    private void speakWithSynth(String text, boolean interrupt, String utteranceId) {
        ensureSynthThread();
        if (interrupt) { synthGen++; synthQueue.clear(); }
        final int gen = synthGen;
        final boolean stop = interrupt;
        synthOrder.execute(() -> {
            if (stop) NvdaPy.synthCancel();
            synthQueue.add(new Object[]{text, utteranceId, gen});
        });
    }

    private void cancelSynth() {
        synthGen++;
        synthQueue.clear();
        synthOrder.execute(NvdaPy::synthCancel);
    }

    private void speakRaw(String text, boolean interrupt, String utteranceId) {
        if (synthActive) { speakWithSynth(text, interrupt, utteranceId); return; }
        if (!ready || restarting) {
            // The engine is starting or being replaced. Nothing goes to the dead one; the phrase
            // waits, with its time, so a restart cannot dump a pile of old phrases on the user.
            pending.add(text, interrupt, android.os.SystemClock.uptimeMillis());
            return;
        }
        Bundle params = new Bundle();
        params.putFloat(TextToSpeech.Engine.KEY_PARAM_VOLUME, Prefs.volume(ctx) / 100f);
        params.putInt(TextToSpeech.Engine.KEY_PARAM_STREAM,
                Prefs.b(ctx, "accessibilityStream", true)
                        ? android.media.AudioManager.STREAM_ACCESSIBILITY
                        : android.media.AudioManager.STREAM_MUSIC);
        int max = TextToSpeech.getMaxSpeechInputLength() - 10;
        boolean first = true;
        while (!text.isEmpty()) {
            String chunk = text.length() > max ? text.substring(0, max) : text;
            text = text.substring(chunk.length());
            String id = (utteranceId != null && text.isEmpty()) ? utteranceId : "u" + (counter++);
            try {
                tts.speak(chunk, (first && interrupt) ? TextToSpeech.QUEUE_FLUSH : TextToSpeech.QUEUE_ADD, params, id);
            } catch (Throwable t) {
                // A dead engine throws here. Without this the throw escaped into the caller, the
                // phrase was lost and every later phrase failed the same way, silently.
                engineFailed("the engine refused to speak");
                return;
            }
            first = false;
        }
    }

    public void cancel() {
        pending.clear();
        if (synthActive || synthBusy || !synthQueue.isEmpty()) cancelSynth();
        if (ready) tts.stop();
    }

    public boolean isSpeaking() { return synthBusy || !synthQueue.isEmpty() || (ready && tts.isSpeaking()); }

    public List<TextToSpeech.EngineInfo> engines() {
        return tts != null ? tts.getEngines() : new ArrayList<>();
    }

    public void shutdown() {
        ready = false;
        starting = false;
        if (tts != null) {
            try { tts.stop(); tts.shutdown(); } catch (Exception ignored) {}
            tts = null;
        }
    }
}
