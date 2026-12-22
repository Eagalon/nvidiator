// Nvidiator Android: where the braille keyboard's keys sit, with no Android in it so the geometry
// can be tested. A key a finger cannot reach, or two keys that overlap, is a bug a blind user has
// no way to report precisely, so the layout is checked rather than eyeballed.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

public final class BrailleLayout {
    private BrailleLayout() { }

    public static final int KEY_SPACE = 6, KEY_DELETE = 7, KEY_ENTER = 8, KEYS = 9;
    public static final int DOTS = 6;

    /**
     * The nine keys as left, top, right, bottom, in the order the board draws them: dots 1, 2 and
     * 3 down the first column, 4, 5 and 6 down the second, and space, delete and enter in the
     * third. A gap of a twentieth of the shorter side separates them, so a finger that lands
     * between two keys hits neither and the chord is not silently wrong.
     */
    public static float[][] rects(int w, int h) {
        float pad = Math.min(w, h) * 0.02f;
        float cw = (w - pad * 4) / 3f;
        float ch = (h - pad * 4) / 3f;
        float[][] out = new float[KEYS][4];
        for (int row = 0; row < 3; row++) {
            for (int col = 0; col < 3; col++) {
                float left = pad + col * (cw + pad);
                float top = pad + row * (ch + pad);
                out[row * 3 + col][0] = left;
                out[row * 3 + col][1] = top;
                out[row * 3 + col][2] = left + cw;
                out[row * 3 + col][3] = top + ch;
            }
        }
        return out;
    }

    /** The key under a touch, or -1 when the touch is in a gap between keys. */
    public static int keyAt(float[][] rects, float x, float y) {
        for (int i = 0; i < rects.length; i++) {
            float[] r = rects[i];
            if (x >= r[0] && x <= r[2] && y >= r[1] && y <= r[3]) return i;
        }
        return -1;
    }

    /** The dot number for a key index, or 0 when it is an action key. */
    public static int dotOf(int key) {
        return key >= 0 && key < DOTS ? key + 1 : 0;
    }
}
