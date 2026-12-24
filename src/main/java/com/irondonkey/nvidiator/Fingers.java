// Nvidiator Android: works out touch gestures from the fingers themselves.
// Plain Java, so it can be tested on a computer.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import java.util.ArrayList;
import java.util.List;

/**
 * Android can find gestures for a screen reader, but not a split tap: one finger rests on an item
 * and another one taps. Its own second-finger double tap only works when both fingers are almost in
 * the same place, and after a second finger it reports nothing until every finger has lifted. So on
 * Android 13 and newer the reader is handed the fingers, and this decides what they mean. Times are
 * those of the events, so a busy moment in the reader does not turn a tap into something else.
 */
final class Fingers {
    /** What the fingers turned out to do. Gesture names are the keys of GestureMap. */
    interface Out {
        void explore();
        void gesture(String key);
        void click();
        void longClick();
        void splitTap();
        void drag(int finger);
        void passThrough();
    }

    static final int DOWN = 0, UP = 1, MOVE = 2, CANCEL = 3, FINGER_DOWN = 5, FINGER_UP = 6;  // as in MotionEvent

    static final long EXPLORE_MS = 300;       // a finger this long on the screen explores
    static final long NEXT_TAP_MS = 260;      // longest pause between taps; Android ends the touch at 300
    static final long HOLD_MS = 500;          // a last tap this long is a tap and hold
    static final long FINGERS_TAP_MS = 400;   // longest tap with several fingers
    static final long SWIPE_START_MS = 150;   // a swipe covers its first centimetre in this time
    static final long SWIPE_PAUSE_MS = 350;   // and each further one in this
    static final long SPLIT_TAP_MS = 300;     // longest tap of the second finger
    static final long SPLIT_REPEAT_MS = 400;  // the second half of a double tap does not press again
    static final long LEFT_ALONE_MS = 150;    // one of two fingers lifted: the other one explores

    private static final int NONE = 0, DECIDING = 1, EXPLORING = 2, OVER = 3;
    private static final int MAX = 32;

    private final Out out;
    private float cm = 63, slop = 16, tapArea = 200, height = 2000;

    private int mode = NONE;
    private final float[] x = new float[MAX], y = new float[MAX], x0 = new float[MAX], y0 = new float[MAX];
    private int down;             // fingers on the screen
    private int most;             // most fingers at once in this touch
    private int first;            // the finger that explores
    private long downAt;
    private boolean moved;
    private long deadline = -1;

    private final List<float[]> path = new ArrayList<>();
    private float markX, markY;
    private boolean swiping, tooSlow;
    private long markAt;

    private int taps, tapFingers;
    private float tapX, tapY;

    private long secondAt = -1, lastSplitTap = -SPLIT_REPEAT_MS - 1;
    private boolean resume;       // exploring stopped for a second finger and goes on when the first one moves

    Fingers(Out out) { this.out = out; }

    void screen(float pixelsPerCm, float touchSlop, float doubleTapArea, float screenHeight) {
        cm = pixelsPerCm;
        slop = touchSlop;
        tapArea = doubleTapArea;
        height = screenHeight;
    }

    /** When {@link #tick} has to be called next, or -1. */
    long deadline() { return deadline; }

    float x() { return x[first]; }
    float y() { return y[first]; }

    /** Android has taken this touch over, or it has ended. */
    void reset() {
        mode = down > 0 ? OVER : NONE;
        taps = 0;
        deadline = -1;
    }

    /** {@code finger} is the one that landed or lifted; the others are in ids, xs and ys. */
    void event(int action, long t, int finger, int n, int[] ids, float[] xs, float[] ys) {
        // A deadline that was due before this event: the reader was busy, but it still comes first.
        if (deadline >= 0 && t > deadline) tick(t);
        for (int i = 0; i < n; i++) {
            if (ids[i] < 0 || ids[i] >= MAX) return;
            x[ids[i]] = xs[i];
            y[ids[i]] = ys[i];
        }
        switch (action) {
            case DOWN: firstDown(t, finger); break;
            case FINGER_DOWN: fingerDown(t, finger, n, ids); break;
            case MOVE: if (mode == DECIDING) moveDeciding(t, n, ids); else if (mode == EXPLORING) moveExploring(n, ids); break;
            case FINGER_UP: fingerUp(t, finger, n, ids); break;
            case UP: lastUp(t, finger, n, ids); break;
            default: down = 0; reset(); break;
        }
    }

    private void firstDown(long t, int finger) {
        down = most = 1;
        first = finger;
        downAt = t;
        begin(finger);
        moved = swiping = tooSlow = resume = false;
        secondAt = -1;
        path.clear();
        path.add(new float[] {x[finger], y[finger]});
        markX = x[finger];
        markY = y[finger];
        if (taps > 0 && tapFingers == 1 && Math.hypot(x[finger] - tapX, y[finger] - tapY) > tapArea) taps = 0;
        mode = DECIDING;
        deadline = t + (taps > 0 && tapFingers == 1 ? HOLD_MS : EXPLORE_MS);
    }

    private void begin(int finger) { x0[finger] = x[finger]; y0[finger] = y[finger]; }

    private double travel(int finger) { return Math.hypot(x[finger] - x0[finger], y[finger] - y0[finger]); }

    private void fingerDown(long t, int finger, int n, int[] ids) {
        down = n;
        begin(finger);
        if (mode == DECIDING) {
            most = Math.max(most, n);
            swiping = false;
            deadline = taps > 0 && tapFingers > 1 ? downAt + HOLD_MS : -1;
            if (n == 3 && atBottom(n, ids)) passThrough();   // Android's own three-finger swipe from the edge
        } else if (mode == EXPLORING) {
            if (n > 2) { over(); return; }
            for (int i = 0; i < n; i++) begin(ids[i]);
            secondAt = t;
            resume = false;
        }
    }

    private boolean atBottom(int n, int[] ids) {
        for (int i = 0; i < n; i++) if (y0[ids[i]] < height - cm * 0.6f) return false;
        return true;
    }

    private void moveDeciding(long t, int n, int[] ids) {
        if (most == 1) {
            path.add(new float[] {x[first], y[first]});
            if (!moved && travel(first) > slop) {
                moved = true;
                if (taps > 0) { taps = 0; deadline = downAt + EXPLORE_MS; }
            }
            if (Math.hypot(x[first] - markX, y[first] - markY) >= cm) {
                if (!swiping && t - downAt > SWIPE_START_MS) tooSlow = true;
                swiping = !tooSlow;
                markX = x[first];
                markY = y[first];
                markAt = t;
            }
            return;
        }
        for (int i = 0; i < n; i++) if (travel(ids[i]) > 2 * slop) moved = true;
        if (most == 2 && n == 2) twoFingers(ids);
    }

    private void moveExploring(int n, int[] ids) {
        if (n == 2) twoFingers(ids);
        else if (n == 1 && resume && travel(ids[0]) > slop) {
            resume = false;
            out.explore();
        }
    }

    /** Two fingers that both move scroll when they go the same way, and are the app's otherwise. */
    private void twoFingers(int[] ids) {
        int a = ids[0], b = ids[1];
        double ta = travel(a), tb = travel(b);
        if (ta < 2 * slop || tb < 2 * slop) return;
        double same = ((x[a] - x0[a]) * (x[b] - x0[b]) + (y[a] - y0[a]) * (y[b] - y0[b])) / (ta * tb);
        if (same > 0.5) {
            over();
            out.drag(a);
        } else passThrough();
    }

    private void passThrough() { over(); out.passThrough(); }

    private void over() { mode = OVER; taps = 0; deadline = -1; }

    private void fingerUp(long t, int finger, int n, int[] ids) {
        down = n - 1;
        int left = ids[0] == finger ? ids[1] : ids[0];
        if (mode == DECIDING) {
            if (finger == first) first = left;
            if (down == 1 && most == 2 && !moved) deadline = t + LEFT_ALONE_MS;
        } else if (mode == EXPLORING && n == 2) {
            boolean tap = finger != first && secondAt >= 0 && t - secondAt <= SPLIT_TAP_MS && travel(finger) <= 2 * slop;
            boolean repeat = secondAt - lastSplitTap <= SPLIT_REPEAT_MS;
            first = left;
            begin(left);
            resume = true;
            secondAt = -1;
            if (tap) {
                lastSplitTap = t;
                if (!repeat) out.splitTap();
            }
        }
    }

    private void lastUp(long t, int finger, int n, int[] ids) {
        down = 0;
        int was = mode;
        mode = NONE;
        deadline = -1;
        if (was != DECIDING) return;
        if (most == 1) {
            path.add(new float[] {x[finger], y[finger]});
            if (swiping && t - markAt <= SWIPE_PAUSE_MS) { taps = 0; out.gesture(swipe(path, cm)); }
            else if (moved) explore();
            else tapped(t, 1);
        } else if (!moved) {
            if (t - downAt <= FINGERS_TAP_MS && most <= 4) tapped(t, most);
            else taps = 0;
        } else {
            taps = 0;
            // The fingers lift one by one: the last one tells how far they went.
            if ((most == 3 || most == 4) && travel(finger) >= cm) {
                out.gesture(most + "fingerSwipe" + way(x[finger] - x0[finger], y[finger] - y0[finger]));
            }
        }
    }

    private void tapped(long t, int fingers) {
        taps = tapFingers == fingers ? taps + 1 : 1;
        tapFingers = fingers;
        tapX = x[first];
        tapY = y[first];
        if (fingers == 1 && taps == 2) { taps = 0; out.click(); }
        else if (taps == 3) sendTaps();
        else deadline = t + NEXT_TAP_MS;
    }

    private void sendTaps() {
        String key = tapFingers + "finger" + (taps == 1 ? "Tap" : taps == 2 ? "DoubleTap" : "TripleTap");
        taps = 0;
        out.gesture(key);
    }

    private void explore() {
        taps = 0;
        if (down > 0) mode = EXPLORING;
        out.explore();
    }

    /** Time has passed without an event. */
    void tick(long now) {
        if (deadline < 0 || now < deadline) return;
        deadline = -1;
        if (down == 0) {
            if (taps == 0) return;
            if (tapFingers == 1) explore(); else sendTaps();
        } else if (mode == DECIDING) {
            if (most > 1 && down > 1) {
                if (taps == 1 && most == tapFingers && most < 4 && !moved) { over(); out.gesture(tapFingers + "fingerDoubleTapHold"); }
            } else if (taps == 1 && tapFingers == 1 && most == 1 && !moved) { over(); out.longClick(); }
            else if (swiping && now - markAt < SWIPE_PAUSE_MS) deadline = markAt + SWIPE_PAUSE_MS;
            else explore();
        }
    }

    /** One stroke, or two with a corner: the corner is the point that makes the longest way round. */
    static String swipe(List<float[]> path, float cm) {
        float[] a = path.get(0), b = path.get(path.size() - 1), corner = a;
        double straight = Math.hypot(b[0] - a[0], b[1] - a[1]), round = 0;
        for (float[] p : path) {
            double r = Math.hypot(p[0] - a[0], p[1] - a[1]) + Math.hypot(b[0] - p[0], b[1] - p[1]);
            if (r > round) { round = r; corner = p; }
        }
        String one = way(corner[0] - a[0], corner[1] - a[1]), two = way(b[0] - corner[0], b[1] - corner[1]);
        boolean turned = round > straight * 1.2 && !one.equals(two)
                && Math.hypot(b[0] - corner[0], b[1] - corner[1]) >= cm / 2
                && Math.hypot(corner[0] - a[0], corner[1] - a[1]) >= cm / 2;
        if (turned) return "swipe" + one + two;
        return "swipe" + (straight >= cm / 2 ? way(b[0] - a[0], b[1] - a[1]) : one);
    }

    private static String way(double dx, double dy) {
        return Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? "Right" : "Left") : (dy > 0 ? "Down" : "Up");
    }
}
