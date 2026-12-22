// Nvidiator Android: what the on-screen braille keyboard decides, with no Android in it, so the
// decisions can be tested without a device. The service draws the keys and inserts the text;
// this class owns the chord, the word buffer and the translation boundary.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import java.util.ArrayList;
import java.util.List;

public final class BrailleKeyboard {
    /** Turns a run of braille cells into text. On the phone this is liblouis; in tests it is a
     *  few lines of arithmetic. */
    public interface Translator {
        String backTranslate(int[] cells);
    }

    /** What the service should do after a key event: insert text, press backspace, say something.
     *  Inserted text is left to the screen reader to echo, so speech is only for what the reader
     *  cannot see, such as the letter a chord produced. */
    public static final class Action {
        public final String insert;
        public final boolean backspace;
        public final String speak;
        /** Translation was not possible, so nothing was inserted and the cells were kept. The
         *  service says so once; the typed cells are not thrown away. */
        public final boolean failed;

        private Action(String insert, boolean backspace, String speak, boolean failed) {
            this.insert = insert;
            this.backspace = backspace;
            this.speak = speak;
            this.failed = failed;
        }

        static Action insert(String text) { return new Action(text, false, null, false); }
        static Action backspace() { return new Action(null, true, null, false); }
        static Action speak(String text) { return new Action(null, false, text, false); }
        static Action nothing() { return new Action(null, false, null, false); }
        static Action failed() { return new Action(null, false, null, true); }

        @Override public String toString() {
            return "Action{insert=" + insert + ", backspace=" + backspace + ", speak=" + speak
                    + ", failed=" + failed + "}";
        }
    }

    public static final int DOTS = 6;

    private final Translator translator;
    private final List<Integer> word = new ArrayList<>();
    private int chord = 0;
    private int held = 0;

    public BrailleKeyboard(Translator translator) {
        this.translator = translator;
    }

    /** The dots held right now, as a mask. */
    public int held() { return held; }

    /** The cells of the word being typed, as masks. */
    public int[] wordCells() {
        int[] out = new int[word.size()];
        for (int i = 0; i < out.length; i++) out[i] = word.get(i);
        return out;
    }

    /** A dot went down. Several at once make one cell, which is how a braille chord is typed. */
    public Action dotDown(int dot) {
        if (dot < 1 || dot > DOTS) return Action.nothing();
        held |= 1 << (dot - 1);
        chord |= 1 << (dot - 1);
        return Action.nothing();
    }

    /** A dot came up. The cell is committed when the last finger leaves the keys, so a chord of
     *  three dots is one cell and not three. */
    public Action dotUp(int dot) {
        if (dot < 1 || dot > DOTS) return Action.nothing();
        held &= ~(1 << (dot - 1));
        if (held != 0) return Action.nothing();
        int cell = chord;
        chord = 0;
        if (cell == 0) return Action.nothing();
        word.add(cell);
        // Say what the cell means, because the screen reader has nothing to read yet: nothing has
        // been inserted into the field. An empty answer means the cell is punctuation or a
        // contraction that only makes sense with the rest of the word, so nothing is said.
        String said = translate(new int[]{cell});
        return said == null || said.isEmpty() ? Action.nothing() : Action.speak(said);
    }

    /** The space key: the word ends here, so the cells are translated as a word and inserted. */
    public Action space() {
        String text = translateWord();
        chord = 0;
        held = 0;
        if (text == null) return Action.failed();
        word.clear();
        return Action.insert(text + " ");
    }

    /** Newline, which also ends the word. */
    public Action enter() {
        String text = translateWord();
        chord = 0;
        held = 0;
        if (text == null) return Action.failed();
        word.clear();
        return Action.insert(text + "\n");
    }

    /** Delete: the last cell of the word if there is one, otherwise the character before it.
     *  Cells go before characters, because a mistyped cell is what a braille typist needs back. */
    public Action delete() {
        if (!word.isEmpty()) {
            int cell = word.remove(word.size() - 1);
            String said = translate(new int[]{cell});
            return said == null || said.isEmpty() ? Action.nothing() : Action.speak(said);
        }
        return Action.backspace();
    }

    /** Anything left when the field loses focus or the keyboard closes is not lost. */
    public Action flush() {
        if (word.isEmpty()) return Action.nothing();
        String text = translateWord();
        if (text == null) return Action.failed();
        word.clear();
        return Action.insert(text);
    }

    private String translateWord() {
        if (word.isEmpty()) return "";
        int[] cells = wordCells();
        return translate(cells);
    }

    /** The text for these cells, "" when the table maps them to nothing, and null when there is
     *  no translation at all. The difference matters: a cell that means nothing is a normal part
     *  of typing, while a missing library must not silently eat a word. */
    private String translate(int[] cells) {
        if (translator == null) return null;
        try {
            String text = translator.backTranslate(cells);
            return text == null ? "" : text;
        } catch (Throwable t) {
            return null;
        }
    }
}
