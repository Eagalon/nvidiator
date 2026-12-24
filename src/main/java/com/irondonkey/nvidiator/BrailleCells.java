// Nvidiator Android: computer braille, the part of the braille keyboard that needs no library.
// A cell is a dot pattern; this turns a run of them into the characters a US 6-dot keyboard
// produces, which is what a typist needs before (and without) contracted translation.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

public final class BrailleCells {
    private BrailleCells() { }

    /** The number sign, dots 3-4-5-6: the cells after it are digits until a space. */
    public static final int NUMBER_SIGN = 0x2C;

    /** Letters, in braille order: dot 1 alone is 'a', dots 1-2 is 'b', and so on. */
    private static final int[] LETTERS = {
        0x01, 0x03, 0x09, 0x19, 0x11, 0x0B, 0x1B, 0x13, 0x0A, 0x1A,
        0x05, 0x07, 0x0D, 0x1D, 0x15, 0x0F, 0x1F, 0x17, 0x0E, 0x1E,
        0x25, 0x27, 0x3A, 0x2D, 0x3D, 0x35,
    };
    private static final char[] LETTER_CHARS = "abcdefghijklmnopqrstuvwxyz".toCharArray();

    /** Punctuation a 6-dot US keyboard needs, by cell: the cell English braille gives each mark
     *  (comma 2, semicolon 23, colon 25, period 256, question 236, exclamation 235, hyphen 36,
     *  apostrophe 3, quotation mark 5, slash 34, equals 2356). Four of these used to sit on cells
     *  no braille standard uses (exclamation 126, hyphen 2356, slash 6, equals 56), so the cell
     *  English braille gives an exclamation mark, a hyphen, a slash or an equals sign typed
     *  nothing at all, and dot 6, which the table called the slash, is the capital sign. */
    private static final int[] PUNCT_CELLS = {0x02, 0x06, 0x12, 0x32, 0x26, 0x16, 0x24, 0x04, 0x10, 0x0C, 0x36};
    private static final char[] PUNCT_CHARS = {',', ';', ':', '.', '?', '!', '-', '\'', '"', '/', '='};

    /** The character for a letter cell, or 0 when the cell is not a letter. */
    public static char letterOf(int cell) {
        for (int i = 0; i < LETTERS.length; i++) if (LETTERS[i] == cell) return LETTER_CHARS[i];
        return 0;
    }

    /** The character for a punctuation cell, or 0 when it is not one of ours. */
    public static char punctuationOf(int cell) {
        for (int i = 0; i < PUNCT_CELLS.length; i++) if (PUNCT_CELLS[i] == cell) return PUNCT_CHARS[i];
        return 0;
    }

    /** The digit for a letter cell while the number sign is in force, or 0. Braille counts a to
     *  j as 1 to 0, so 'j' is zero and not ten. */
    public static char digitOf(int cell) {
        char letter = letterOf(cell);
        if (letter == 'j') return '0';
        if (letter >= 'a' && letter <= 'i') return (char) ('1' + (letter - 'a'));
        return 0;
    }

    /**
     * Computer braille cells to text, with the number sign handled the way a 6-dot keyboard
     * expects: it applies to the cells that follow until a space, and a cell that is not a
     * digit ends it.
     */
    public static String toText(int[] cells) {
        StringBuilder out = new StringBuilder();
        boolean number = false;
        for (int cell : cells) {
            if (cell == 0) {
                out.append(' ');
                number = false;
                continue;
            }
            if (cell == NUMBER_SIGN) {
                number = true;
                continue;
            }
            if (number) {
                char digit = digitOf(cell);
                if (digit != 0) {
                    out.append(digit);
                    continue;
                }
                number = false;
            }
            char letter = letterOf(cell);
            if (letter != 0) {
                out.append(letter);
                continue;
            }
            char punct = punctuationOf(cell);
            if (punct != 0) {
                out.append(punct);
                continue;
            }
            // A cell this keyboard has no character for is left out rather than guessed at: a
            // wrong character in someone's text is worse than a missing one they can hear.
        }
        return out.toString();
    }

    /** What to say for a single cell: the character it produces, spelled out by the caller. */
    public static String spokenFor(int cell) {
        if (cell == 0) return "space";
        if (cell == NUMBER_SIGN) return "number sign";
        char letter = letterOf(cell);
        char punct = punctuationOf(cell);
        if (letter != 0) return String.valueOf(letter);
        if (punct != 0) return String.valueOf(punct);
        return "";
    }
}
