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

    /** Every phrase used to open, write and close this file on the thread that was speaking, so
     *  every keystroke paid for a disk write. One background thread does the writing now, in the
     *  order the phrases were spoken, and nothing waits for it. */
    private static final java.util.concurrent.ExecutorService writer =
            java.util.concurrent.Executors.newSingleThreadExecutor(r -> {
                Thread t = new Thread(r, "speech-history");
                t.setDaemon(true);
                return t;
            });

    private SpeechHistory() {}

    /** Loads the saved history, keeping only the newest MAX lines, and rewrites the file trimmed:
     *  called once when the screen reader starts. The file used to grow for as long as the reader
     *  was installed, and every start read all of it. */
    public static synchronized void init(Context c) {
        if (file != null || c == null) return;
        file = new File(c.getApplicationContext().getFilesDir(), "speechHistory.txt");
        if (!file.isFile()) return;
        List<String> all = new ArrayList<>();
        try (BufferedReader r = new BufferedReader(
                new InputStreamReader(new FileInputStream(file), "UTF-8"))) {
            String line;
            while ((line = r.readLine()) != null) all.add(line);
        } catch (Throwable ignored) {
        }
        List<String> kept = HistoryTrim.keepLast(all, MAX);
        lines.addAll(kept);
        if (kept.size() != all.size()) rewrite(kept);
    }

    /** Writes the given lines over the history file, on the writer thread. */
    private static void rewrite(final List<String> kept) {
        writer.execute(() -> {
            if (file == null) return;
            try (OutputStreamWriter w = new OutputStreamWriter(
                    new FileOutputStream(file, false), "UTF-8")) {
                for (String line : kept) {
                    w.write(line);
                    w.write("\n");
                }
            } catch (Throwable ignored) {
            }
        });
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
        rewrite(new ArrayList<>());
    }

    private static void appendToFile(final String text) {
        if (file == null) return;
        writer.execute(() -> {
            try (OutputStreamWriter w = new OutputStreamWriter(
                    new FileOutputStream(file, true), "UTF-8")) {
                w.write(text);
                w.write("\n");
            } catch (Throwable ignored) {
            }
        });
    }

    public static synchronized void addListener(Listener l) { listeners.add(l); }

    public static synchronized void removeListener(Listener l) { listeners.remove(l); }

    public static synchronized boolean hasListeners() { return !listeners.isEmpty(); }
}
