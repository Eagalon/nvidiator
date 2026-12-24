// Nvidiator Android: the on-screen braille keyboard's keys. Six dots in two columns, with space,
// delete and enter beside them, all drawn here so the layout can be the same on every phone and
// so several fingers can rest on different dots at once.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;
import android.util.SparseIntArray;
import android.view.MotionEvent;
import android.view.View;

public class BrailleBoard extends View {
    public interface Listener {
        void dotDown(int dot);
        void dotUp(int dot);
        void space();
        void backspace();
        void enter();
    }

    /** Keys 0 to 5 are the dots; the rest are the action keys. Where they sit is BrailleLayout's
     *  job, so the geometry can be tested without a screen. */
    private static final int KEY_SPACE = BrailleLayout.KEY_SPACE, KEY_DELETE = BrailleLayout.KEY_DELETE,
            KEY_ENTER = BrailleLayout.KEY_ENTER, KEYS = BrailleLayout.KEYS;

    private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint text = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF[] rects = new RectF[KEYS];
    /** Which key each finger is on, by pointer id, so a chord is a set of fingers and not a set
     *  of taps. */
    private final SparseIntArray fingerKey = new SparseIntArray();
    private final boolean[] pressed = new boolean[KEYS];
    private Listener listener;

    public BrailleBoard(Context c) {
        super(c);
        for (int i = 0; i < KEYS; i++) rects[i] = new RectF();
        text.setTextAlign(Paint.Align.CENTER);
        setFocusable(false);
        // The screen reader must not explore this view: a braille chord is several fingers down
        // at once, which touch exploration would turn into a swipe. The service speaks instead.
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
    }

    public void setListener(Listener l) { listener = l; }

    @Override protected void onSizeChanged(int w, int h, int ow, int oh) {
        super.onSizeChanged(w, h, ow, oh);
        float[][] laid = BrailleLayout.rects(w, h);
        for (int i = 0; i < KEYS; i++) {
            rects[i].set(laid[i][0], laid[i][1], laid[i][2], laid[i][3]);
        }
        text.setTextSize((h - Math.min(w, h) * 0.08f) / 3f * 0.34f);
    }

    @Override protected void onDraw(Canvas c) {
        super.onDraw(c);
        // The labels follow the key indices: dots 1, 2 and 3 down the left column, 4, 5 and 6
        // down the middle, space, delete and enter down the right. Written column by column to
        // match BrailleLayout.rects, which places each key by its column and row.
        String[] labels = {"1", "2", "3",
            "4", "5", "6", getString(R.string.braille_key_space),
            getString(R.string.braille_key_delete), getString(R.string.braille_key_enter)};
        for (int i = 0; i < KEYS; i++) {
            RectF r = rects[i];
            fill.setColor(pressed[i] ? 0xFF3A6EA5 : 0xFF202020);
            c.drawRoundRect(r, r.width() * 0.12f, r.height() * 0.12f, fill);
            text.setColor(0xFFF0F0F0);
            float y = r.centerY() - (text.descent() + text.ascent()) / 2f;
            c.drawText(labels[i], r.centerX(), y, text);
        }
    }

    private String getString(int id) { return getContext().getString(id); }

    private int keyAt(float x, float y) {
        float[][] laid = new float[KEYS][];
        for (int i = 0; i < KEYS; i++) {
            laid[i] = new float[]{rects[i].left, rects[i].top, rects[i].right, rects[i].bottom};
        }
        return BrailleLayout.keyAt(laid, x, y);
    }

    private void press(int key) {
        if (key < 0 || key >= KEYS || listener == null) return;
        pressed[key] = true;
        invalidate();
        if (key < 6) listener.dotDown(key + 1);
        else if (key == KEY_SPACE) listener.space();
        else if (key == KEY_DELETE) listener.backspace();
        else listener.enter();
    }

    private void release(int key) {
        if (key < 0 || key >= KEYS) return;
        pressed[key] = false;
        invalidate();
        if (key < 6 && listener != null) listener.dotUp(key + 1);
    }

    @Override public boolean onTouchEvent(MotionEvent e) {
        switch (e.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
            case MotionEvent.ACTION_POINTER_DOWN: {
                int i = e.getActionIndex();
                int key = keyAt(e.getX(i), e.getY(i));
                if (key < 0) return true;
                fingerKey.put(e.getPointerId(i), key);
                press(key);
                return true;
            }
            case MotionEvent.ACTION_UP:
            case MotionEvent.ACTION_POINTER_UP: {
                int i = e.getActionIndex();
                int id = e.getPointerId(i);
                int key = fingerKey.get(id, -1);
                fingerKey.delete(id);
                release(key);
                return true;
            }
            case MotionEvent.ACTION_CANCEL: {
                for (int i = 0; i < fingerKey.size(); i++) release(fingerKey.valueAt(i));
                fingerKey.clear();
                return true;
            }
            default:
                return true;
        }
    }
}
