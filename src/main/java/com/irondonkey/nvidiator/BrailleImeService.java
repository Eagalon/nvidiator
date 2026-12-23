// Nvidiator Android: the on-screen braille keyboard, as an input method. Six dots in two
// columns, with space, delete and enter; a chord of fingers is one cell, and a word is inserted
// when it ends.
//
// Input is computer braille (a cell is the character it is), which needs no translation library
// and so works the moment the keyboard is switched on. Contracted input, where a word's cells are
// translated by liblouis, is separate work: it needs the Python bridge running, and the keyboard
// must not stop working when the reader's service is off.
//
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.inputmethodservice.InputMethodService;
import android.speech.tts.TextToSpeech;
import android.view.View;
import android.view.inputmethod.InputConnection;

public class BrailleImeService extends InputMethodService implements BrailleBoard.Listener {
    private BrailleKeyboard keyboard;
    private TextToSpeech tts;
    private boolean hintSpoken;

    @Override public void onCreate() {
        super.onCreate();
        keyboard = new BrailleKeyboard(this::translate);
        try {
            tts = new TextToSpeech(this, status -> {
                if (status == TextToSpeech.SUCCESS) {
                    tts.setLanguage(java.util.Locale.getDefault());
                }
            });
        } catch (Throwable t) {
            tts = null;
        }
    }

    /** The keyboard's translator: computer braille unless the user asked for contracted input, in
     *  which case liblouis does the work through the Python bridge. Null means "no translation on
     *  this phone", which the keyboard reports instead of inserting nothing. */
    private String translate(int[] cells) {
        if (!Prefs.brailleContracted(this)) return BrailleCells.toText(cells);
        StringBuilder csv = new StringBuilder();
        for (int i = 0; i < cells.length; i++) {
            if (i > 0) csv.append(',');
            csv.append(cells[i]);
        }
        return NvdaPy.brailleBackTranslate(csv.toString());
    }

    /** Starting the Python side takes seconds, so it happens while the user is still reaching for
     *  the keys rather than on the first word they type. */
    private void warmUpTranslation() {
        if (!Prefs.brailleContracted(this) || NvdaPy.ready()) return;
        final android.content.Context ctx = getApplicationContext();
        new Thread(() -> { try { NvdaPy.ensure(ctx); } catch (Throwable ignored) { } }).start();
    }

    @Override public void onStartInput(android.view.inputmethod.EditorInfo info, boolean restarting) {
        warmUpTranslation();
        super.onStartInput(info, restarting);
    }

    @Override public void onDestroy() {
        if (tts != null) {
            try { tts.shutdown(); } catch (Throwable ignored) { }
            tts = null;
        }
        super.onDestroy();
    }

    @Override public View onCreateInputView() {
        BrailleBoard board = new BrailleBoard(this);
        board.setListener(this);
        if (!hintSpoken) {
            hintSpoken = true;
            // Said once, because the keys are drawn and a blind user cannot read them: dots 1, 2
            // and 3 down the left, 4, 5 and 6 down the right, and space, delete and enter beside.
            speak(getString(R.string.braille_ime_hint));
        }
        return board;
    }

    @Override public boolean onEvaluateFullscreenMode() {
        // The keyboard takes the bottom of the screen, not the whole of it: the field being typed
        // into stays visible above.
        return false;
    }

    @Override public void onFinishInput() {
        act(keyboard.flush());
        super.onFinishInput();
    }

    // --- the board's keys ---------------------------------------------------------------------

    @Override public void dotDown(int dot) { act(keyboard.dotDown(dot)); }

    @Override public void dotUp(int dot) { act(keyboard.dotUp(dot)); }

    @Override public void space() { act(keyboard.space()); }

    @Override public void backspace() { act(keyboard.delete()); }

    @Override public void enter() { act(keyboard.enter()); }

    /** One place where a decision becomes text, a backspace or speech, so every key behaves the
     *  same way and nothing is inserted twice. */
    private void act(BrailleKeyboard.Action a) {
        if (a == null) return;
        InputConnection ic = getCurrentInputConnection();
        if (a.insert != null && ic != null) ic.commitText(a.insert, 1);
        if (a.backspace && ic != null) ic.deleteSurroundingText(1, 0);
        if (a.failed) speak(getString(R.string.braille_no_translation));
        else if (a.speak != null && !a.speak.isEmpty()) speak(a.speak);
    }

    private void speak(String text) {
        if (text == null || text.isEmpty()) return;
        try {
            if (tts != null) tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, "braille");
        } catch (Throwable ignored) {
        }
    }
}
