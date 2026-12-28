// Nvidiator Android: plays NVDA's own sound files (from NVDA's source/waves folder).
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.content.Context;
import android.content.res.AssetFileDescriptor;
import android.media.AudioAttributes;
import android.media.SoundPool;

import java.util.HashMap;
import java.util.Map;

public final class Sounds {
    public static final String[] NAMES = {
            "start", "exit", "browseMode", "focusMode", "error", "textError", "suggestionsOpened", "suggestionsClosed",
            "screenCurtainOn", "screenCurtainOff", "clipboardPush", "clipboardReceive", "connected", "disconnected",
            // Ours, not NVDA's: the short tone under the boundary and wrap announcements, so the cue
            // is fast even when the speech is long, and so it still comes when speech is off.
            "navigationBoundary"};
    private static SoundPool pool;
    private static final Map<String, Integer> ids = new HashMap<>();
    private static final Map<String, Boolean> loaded = new HashMap<>();
    private static final Map<String, Boolean> pending = new HashMap<>();
    private static Context app;
    public static volatile float volume = 1f;
    /** False (default) plays on the accessibility stream, true on the media stream. */
    public static volatile boolean mediaStream = false;

    private Sounds() {}

    /** Rebuilds the sound pool after the stream setting changed. */
    public static synchronized void reinit(Context c) {
        if (pool == null) return;
        try { pool.release(); } catch (Throwable ignored) {}
        pool = null;
        ids.clear(); loaded.clear(); pending.clear();
        init(c);
    }

    public static synchronized void init(Context c) {
        if (pool != null) return;
        app = c.getApplicationContext();
        pool = new SoundPool.Builder()
                .setMaxStreams(4)
                .setAudioAttributes(new AudioAttributes.Builder()
                        .setUsage(mediaStream ? AudioAttributes.USAGE_MEDIA : AudioAttributes.USAGE_ASSISTANCE_ACCESSIBILITY)
                        .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                        .build())
                .build();
        pool.setOnLoadCompleteListener((p, sampleId, status) -> {
            synchronized (Sounds.class) {
                for (Map.Entry<String, Integer> e : ids.entrySet()) {
                    if (e.getValue() == sampleId) {
                        loaded.put(e.getKey(), status == 0);
                        if (Boolean.TRUE.equals(pending.remove(e.getKey())) && status == 0) {
                            p.play(sampleId, volume, volume, 1, 0, 1f);
                        }
                    }
                }
            }
        });
        for (String n : NAMES) {
            try (AssetFileDescriptor fd = app.getAssets().openFd("waves/" + n + ".wav")) {
                ids.put(n, pool.load(fd, 1));
            } catch (Exception ignored) {
            }
        }
    }

    /** Plays a .wav file from a path, such as a sound shipped inside an add-on. */
    public static synchronized void playFile(String path) {
        NvidiatorService.noteAudioOutput();
        if (pool == null || app == null || path == null) return;
        if (!Prefs.sounds(app)) return;
        playFileStereo(path, 100f, 100f);
    }

    /** Plays a wave file with stereo volumes (0.0-1.0 per side), so add-ons' spatial
     *  audio keeps its direction. */
    public static synchronized void playFileStereo(String path, float lv, float rv) {
        if (pool == null || app == null || path == null) return;
        if (!Prefs.sounds(app)) return;
        Integer id = ids.get(path);
        if (id == null) {
            if (!new java.io.File(path).isFile()) return;
            id = pool.load(path, 1);
            ids.put(path, id);
        }
        if (Boolean.TRUE.equals(loaded.get(path))) pool.play(id, volume * lv / 100f, volume * rv / 100f, 1, 0, 1f);
        else pending.put(path, true);
    }

    /** Plays an NVDA sound by name, like nvwave.playWaveFile("waves\\start.wav"). */
    /** Advanced settings' sound volume: 0-100 percent of full level. */
    public static synchronized void setVolume(int percent) {
        volume = Math.max(0f, Math.min(1f, percent / 100f));
    }

    public static synchronized int getVolume() {
        return Math.round(volume * 100f);
    }

    public static synchronized void play(String name) {
        if (pool == null || app == null) return;
        if (!Prefs.sounds(app) && !"error".equals(name)) return;
        Integer id = ids.get(name);
        if (id == null) return;
        if (Boolean.TRUE.equals(loaded.get(name))) {
            pool.play(id, volume, volume, 1, 0, 1f);
        } else {
            pending.put(name, true);
        }
    }
}
