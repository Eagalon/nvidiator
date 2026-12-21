// Nvidiator Android: the text behind the speech viewer (NVDA's Tools > Speech viewer) - a real
// history: every line Nvidiator speaks is kept, up to 500, and survives a restart (kept in the
// app's files as speechHistory.txt).
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.content.Context;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.util.ArrayList;
import java.util.List;

public final class SpeechHistory {
    public interface Listener { void onSpoken(String text); }

    private static final int MAX = 500;
    private static final List<String> lines = new ArrayList<>();
    private static final List<Listener> listeners = new ArrayList<>();
    private static File file;

    private SpeechHistory() {}

    /** Loads the saved history; called once when the screen reader starts. */
    public static synchronized void init(Context c) {
        if (file != null || c == null) return;
        file = new File(c.getApplicationContext().getFilesDir(), "speechHistory.txt");
        if (!file.isFile()) return;
        try (BufferedReader r = new BufferedReader(
                new InputStreamReader(new FileInputStream(file), "UTF-8"))) {
            String line;
            while ((line = r.readLine()) != null) {
                if (!line.isEmpty()) lines.add(line);
            }
            while (lines.size() > MAX) lines.remove(0);
        } catch (Throwable ignored) {
        }
    }

    public static synchronized void add(String text) {
        if (text == null || text.trim().isEmpty()) return;
        lines.add(text);
        while (lines.size() > MAX) lines.remove(0);
        appendToFile(text);
        for (Listener l : new ArrayList<>(listeners)) l.onSpoken(text);
    }

    public static synchronized List<String> snapshot() { return new ArrayList<>(lines); }

    public static synchronized void clear() {
        lines.clear();
        if (file != null) {
            try { new FileOutputStream(file).close(); } catch (Throwable ignored) {
            }
        }
    }

    private static void appendToFile(String text) {
        if (file == null) return;
        try (OutputStreamWriter w = new OutputStreamWriter(
                new FileOutputStream(file, true), "UTF-8")) {
            w.write(text);
            w.write("\n");
        } catch (Throwable ignored) {
        }
    }

    public static synchronized void addListener(Listener l) { listeners.add(l); }

    public static synchronized void removeListener(Listener l) { listeners.remove(l); }

    public static synchronized boolean hasListeners() { return !listeners.isEmpty(); }
}
