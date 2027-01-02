// Nvidiator Android: draws an add-on's dialog as a form on screen. The dialog's controls are
// recorded by the wx layer in Python; this activity shows them with the real Android widget
// for each one, bridges every touch through the widget's own Android listener
// (AdapterView.OnItemSelectedListener for spinners, AdapterView.OnItemClickListener for
// lists, SeekBar.OnSeekBarChangeListener for sliders...), sends every change back through
// wx._formAction, refreshes itself when the add-on updates the dialog, and closes when the
// user closes it — always, whatever the add-on did.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.app.Activity;
import java.util.concurrent.atomic.AtomicReference;
import android.content.Context;
import android.content.Intent;
import android.graphics.Typeface;
import android.os.Bundle;
import android.text.InputType;
import android.text.method.PasswordTransformationMethod;
import android.util.Log;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.AdapterView;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.ProgressBar;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.ToggleButton;

import org.json.JSONArray;
import org.json.JSONObject;

import java.lang.ref.WeakReference;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

public class WxFormActivity extends Activity {
    public static volatile WxFormActivity currentForm;
    private static final String TAG = "Nvidiator";
    /** Every open form, by token. A close or update always reaches the RIGHT activity. */
    private static final ConcurrentHashMap<String, WeakReference<WxFormActivity>> live =
            new ConcurrentHashMap<>();

    private String token = "";
    private String currentPayload = "";
    private final java.util.ArrayDeque<String> dialogStack = new java.util.ArrayDeque<>();
    private final java.util.HashMap<String, String> stackPayloads = new java.util.HashMap<>();
    private static final java.util.Set<String> closedByPython = java.util.Collections.newSetFromMap(new ConcurrentHashMap<>());
    private LinearLayout column;
    /** The container the current widget lands in (a layout row, or the column itself). */
    private LinearLayout host;
    /** One entry per widget, in the same order as Python's list. */
    private final List<String> kinds = new ArrayList<>();
    private final List<View> widgetViews = new ArrayList<>();
    private final List<View> widgetContainers = new ArrayList<>();
    /** The selection each spinner/list was seeded with, so the layout's own
     * AdapterView callbacks are never reported as user changes. */
    private final List<Integer> seeded = new ArrayList<>();
    /** The item numbers of each results tree's rows, by widget number. Kept here (and not in the
     * click listener) so a tree that fills in after a search opens the row that was tapped. */
    private final java.util.HashMap<Integer, JSONArray> treeIds = new java.util.HashMap<>();
    private final java.util.HashMap<Integer, Integer> choiceSelections = new java.util.HashMap<>();
    private final java.util.HashMap<Integer, List<String>> choiceOptions = new java.util.HashMap<>();
    private final java.util.HashMap<Integer, String> dateValues = new java.util.HashMap<>();
    private final java.util.HashMap<Integer, Boolean> listMulti = new java.util.HashMap<>();
    private final java.util.HashMap<Integer, Set<Integer>> listChecked = new java.util.HashMap<>();
    private final java.util.HashMap<Integer, List<String>> listItems = new java.util.HashMap<>();

    /** Starts the form with this widget-tree JSON (wx's payload). */
    static void show(Context c, String payload) {
        try {
            JSONObject p = new JSONObject(payload);
            String newTok = p.optString("token", "");
            if (!newTok.isEmpty()) closedByPython.remove(newTok);
            WxFormActivity cur = top.get();
            if (cur != null && !cur.isFinishing()) {
                if (p.optBoolean("alert", false)) {
                    cur.runOnUiThread(() -> cur.showAlertOverlay(p));
                    return;
                }
                // Reuse the live form activity with an internal stack so nested modal dialogs
                // (Donate, Theme Type, Search) never recreate the activity or race with onDestroy().
                cur.runOnUiThread(() -> cur.pushOrUpdateDialog(payload, newTok));
                return;
            }
        } catch (Throwable ignored) {}
        Intent i = new Intent(c, WxFormActivity.class);
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        i.putExtra("payload", payload);
        c.startActivity(i);
    }

    private void pushOrUpdateDialog(String payload, String newTok) {
        if (isFinishing()) return;
        if (newTok != null && !newTok.isEmpty() && newTok.equals(token)) {
            applyUpdate(payload);
            return;
        }
        if (token != null && !token.isEmpty() && !token.equals(newTok)) {
            // Save parent dialog onto stack (avoiding duplicate entries)
            dialogStack.remove(token);
            dialogStack.push(token);
            stackPayloads.put(token, snapshotCurrentPayload());
            live.put(token, new WeakReference<>(this));
        }
        if (newTok != null && !newTok.isEmpty()) {
            dialogStack.remove(newTok);
            stackPayloads.remove(newTok);
        }
        render(payload);
        if (!token.isEmpty()) live.put(token, new WeakReference<>(this));
    }

    private String snapshotCurrentPayload() {
        try {
            if (currentPayload == null || currentPayload.isEmpty()) return "";
            JSONObject p = new JSONObject(currentPayload);
            JSONArray widgets = p.optJSONArray("widgets");
            if (widgets != null && widgets.length() == kinds.size()) {
                for (int i = 0; i < widgets.length(); i++) {
                    JSONObject w = widgets.optJSONObject(i);
                    Object v = readValue(i);
                    if (w != null && v != null) w.put("value", v);
                }
            }
            return p.toString();
        } catch (Throwable ignored) {
            return currentPayload == null ? "" : currentPayload;
        }
    }

    private void showAlertOverlay(JSONObject p) {
        final String alertTok = p.optString("token", "");
        String title = p.optString("title", "Message");
        String message = p.optString("message", "");
        JSONArray btns = p.optJSONArray("buttons");
        android.app.AlertDialog.Builder b = new android.app.AlertDialog.Builder(this);
        if (!title.isEmpty()) b.setTitle(title);
        if (!message.isEmpty()) b.setMessage(message);
        final boolean[] answered = new boolean[]{false};
        java.util.function.Consumer<String> send = (bname) -> {
            if (answered[0]) return;
            answered[0] = true;
            NvidiatorService s = NvidiatorService.get();
            if (s != null && !alertTok.isEmpty()) {
                final String act = "{\"kind\":\"std\",\"b\":\"" + bname + "\",\"values\":{}}";
                s.runFormAction(() -> {
                    try { NvdaPy.module("wx").callAttr("_formAction", alertTok, act); }
                    catch (Throwable ignored) {}
                });
            }
        };
        if (btns != null && btns.length() > 0) {
            for (int k = 0; k < btns.length(); k++) {
                final String bn = btns.optString(k, "ok");
                String lbl = stdLabel(bn);
                if (k == 0) b.setPositiveButton(lbl, (d, w) -> send.accept(bn));
                else if (k == 1) b.setNegativeButton(lbl, (d, w) -> send.accept(bn));
                else b.setNeutralButton(lbl, (d, w) -> send.accept(bn));
            }
        } else {
            b.setPositiveButton(stdLabel("ok"), (d, w) -> send.accept("ok"));
        }
        b.setOnCancelListener(d -> send.accept("cancel"));
        try { b.show(); } catch (Throwable t) { send.accept("ok"); }
    }

    /** The live form for this token, or null. */
    private static WxFormActivity byToken(String token) {
        if (token == null) return null;
        WeakReference<WxFormActivity> ref = live.get(token);
        WxFormActivity a = ref != null ? ref.get() : null;
        if (a != null && a.isFinishing()) return null;
        return a;
    }

    /** Applies an updated tree to the open form (only if it still shows this dialog). */
    static void update(String payload) {
        String tok = tokenOf(payload);
        WxFormActivity a = byToken(tok);
        if (a == null) return;
        a.runOnUiThread(() -> a.applyUpdate(payload));
    }

    private static String tokenOf(String payload) {
        try {
            return new JSONObject(payload).optString("token", "");
        } catch (Exception e) {
            return "";
        }
    }

    /** Python (or the add-on) closed the dialog: the screen goes away at once. */
    static void close(String tok) {
        if (tok != null && !tok.isEmpty()) closedByPython.add(tok);
        WxFormActivity a = byToken(tok);
        if (a != null) {
            a.runOnUiThread(() -> a.closeToken(tok));
        }
    }

    private void closeToken(String tok) {
        if (tok == null || tok.isEmpty()) {
            if (!isFinishing()) finish();
            return;
        }
        live.remove(tok);
        if (!tok.equals(token)) {
            dialogStack.remove(tok);
            stackPayloads.remove(tok);
            return;
        }
        while (!dialogStack.isEmpty()) {
            String parentTok = dialogStack.pop();
            String parentPayload = stackPayloads.remove(parentTok);
            if (closedByPython.contains(parentTok)) {
                live.remove(parentTok);
                continue;
            }
            if (parentPayload != null && !parentPayload.isEmpty()) {
                token = parentTok;
                render(parentPayload);
                live.put(parentTok, new WeakReference<>(this));
                return;
            }
        }
        token = "";
        if (!isFinishing()) finish();
    }

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        currentForm = this;
        String payload = getIntent().getStringExtra("payload");
        if (payload == null) { finish(); return; }
        render(payload);
        if (!token.isEmpty()) live.put(token, new WeakReference<>(this));
    }

    /** Single host: a second Show from Python lands here (singleTop) instead of building a
     *  second window. The same dialog is only brought forward; another one replaces the
     *  content without destroying the screen, so Python is never told "closed" by mistake. */
    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        String payload = intent.getStringExtra("payload");
        if (payload == null) return;
        String newTok = tokenOf(payload);
        pushOrUpdateDialog(payload, newTok);
    }

    @Override
    protected void onDestroy() {
        top.compareAndSet(this, null);
        java.util.List<String> toNotify = new java.util.ArrayList<>();
        if (token != null && !token.isEmpty()) {
            live.remove(token);
            if (!closedByPython.remove(token)) toNotify.add(token);
        }
        while (!dialogStack.isEmpty()) {
            String pt = dialogStack.pop();
            stackPayloads.remove(pt);
            live.remove(pt);
            if (!closedByPython.remove(pt)) toNotify.add(pt);
        }
        if (!toNotify.isEmpty()) {
            NvidiatorService s = NvidiatorService.get();
            if (s != null) s.runFormAction(() -> {
                for (String tok : toNotify) {
                    try {
                        NvdaPy.module("wx").callAttr("_formClosed", tok);
                    } catch (Throwable t) {
                        Log.w(TAG, "form closed notify", t);
                    }
                }
            });
        }
        super.onDestroy();
        if (currentForm == this) currentForm = null;
    }

    // --- building ------------------------------------------------------------------------------

    private void render(String payload) {
        try {
            JSONObject p = new JSONObject(payload);
            token = p.optString("token", token);
            currentPayload = payload;
            kinds.clear();
            widgetViews.clear();
            widgetContainers.clear();
            seeded.clear();
            treeIds.clear();
            choiceSelections.clear();
            choiceOptions.clear();
            dateValues.clear();
            listMulti.clear();
            listChecked.clear();
            listItems.clear();
            host = column;

            ScrollView scroll = new ScrollView(this);
            scroll.setBackgroundColor(Ui.BG);
            scroll.setFillViewport(true);
            scroll.setSmoothScrollingEnabled(true);
            scroll.setVerticalScrollBarEnabled(true);
            column = new LinearLayout(this);
            column.setOrientation(LinearLayout.VERTICAL);
            int pad = Ui.dp(this, 16);
            column.setPadding(pad, pad, pad, pad);
            scroll.addView(column);

            String title = p.optString("title", "");
            if (!title.isEmpty()) Ui.heading(this, column, title, 22);

            JSONArray widgets = p.optJSONArray("widgets");
            RadioGroup group = null;
            if (widgets != null) {
                int curRow = Integer.MIN_VALUE;
                LinearLayout rowGroup = null;
                for (int i = 0; i < widgets.length(); i++) {
                    JSONObject w = widgets.optJSONObject(i);
                    if (w == null) continue;
                    String t = w.optString("t");
                    if ("radio".equals(t)) {
                        if (group == null) {
                            group = newRadioGroup();
                            host = rowGroup != null ? rowGroup : column;
                            group.setTag(host);
                            host.addView(group);
                        }
                        addRadio(group, w, i);
                        continue;
                    }
                    group = null;
                    int r = w.optInt("row", -1);
                    if (r != curRow) {
                        curRow = r;
                        rowGroup = new LinearLayout(this);
                        rowGroup.setOrientation(LinearLayout.HORIZONTAL);
                        column.addView(rowGroup);
                    }
                    host = rowGroup;
                    // One broken widget must never kill the whole dialog: a device-specific
                    // view failure renders as a plain text line and the rest of the form,
                    // with every working control, still opens and still saves.
                    try {
                        addWidget(w, i);
                        if ((!w.optBoolean("shown", true) || w.optBoolean("decorative", false)) && !widgetContainers.isEmpty()) {
                            View cView = widgetContainers.get(widgetContainers.size() - 1);
                            if (cView != null) {
                                cView.setVisibility(View.GONE);
                                cView.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
                            }
                        }
                    } catch (Throwable we) {
                        Log.e(TAG, "widget " + i + " (" + t + ") failed to render", we);
                        host = rowGroup;
                        try {
                            kinds.add("label");
                            widgetViews.add(null);
                            widgetContainers.add(null);
                            seeded.add(Integer.MIN_VALUE);
                            android.widget.TextView fallback = new android.widget.TextView(this);
                            fallback.setTextColor(Ui.FG);
                            String lbl = w.optString("label", "");
                            fallback.setText(lbl.isEmpty() ? ("(" + t + ")") : lbl);
                            host.addView(fallback);
                        } catch (Throwable ignored) {}
                    }
                }
                // Balance horizontal rows so multi-button rows (e.g. ButtonHelper) share width
                // evenly and never push buttons like Donate / PayPal / InstaPay off-screen.
                for (int cIdx = 0; cIdx < column.getChildCount(); cIdx++) {
                    View rowV = column.getChildAt(cIdx);
                    if (rowV instanceof LinearLayout && ((LinearLayout) rowV).getOrientation() == LinearLayout.HORIZONTAL) {
                        LinearLayout rowLL = (LinearLayout) rowV;
                        int count = rowLL.getChildCount();
                        if (count > 2) {
                            // Stack 3+ buttons vertically full-width (e.g. NavSounds Theme Store / Import Sound Theme / Folders)
                            // so every button has full readable width and never clips off-screen.
                            rowLL.setOrientation(LinearLayout.VERTICAL);
                            rowLL.setLayoutParams(new LinearLayout.LayoutParams(
                                    LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
                            int gap = Ui.dp(this, 6);
                            for (int k = 0; k < count; k++) {
                                View child = rowLL.getChildAt(k);
                                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                                        LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
                                lp.setMargins(0, k > 0 ? gap : 0, 0, 0);
                                child.setLayoutParams(lp);
                            }
                        } else if (count == 2) {
                            rowLL.setLayoutParams(new LinearLayout.LayoutParams(
                                    LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
                            int gap = Ui.dp(this, 4);
                            for (int k = 0; k < count; k++) {
                                View child = rowLL.getChildAt(k);
                                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                                        0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
                                lp.setMargins(k > 0 ? gap : 0, 0, 0, 0);
                                child.setLayoutParams(lp);
                            }
                        } else if (count == 1) {
                            rowLL.setLayoutParams(new LinearLayout.LayoutParams(
                                    LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
                            View child = rowLL.getChildAt(0);
                            child.setLayoutParams(new LinearLayout.LayoutParams(
                                    LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
                        }
                    }
                }
                host = column;
            }

            JSONArray buttons = p.optJSONArray("buttons");
            if (buttons != null && buttons.length() > 0) {
                LinearLayout bar = new LinearLayout(this);
                bar.setOrientation(LinearLayout.VERTICAL);
                bar.setPadding(0, Ui.dp(this, 12), 0, 0);
                for (int i = 0; i < buttons.length(); i++) {
                    String bname = buttons.optString(i);
                    Button btn = new Button(this);
                    btn.setText(stdLabel(bname));
                    btn.setAllCaps(false);
                    btn.setMinHeight(Ui.dp(this, 48));
                    btn.setOnClickListener(v -> sendStd(bname));
                    bar.addView(btn);
                }
                column.addView(bar);
            }
            setContentView(scroll);
            final int wantFocus = p.optInt("focus", -1);
            if (wantFocus >= 0) scroll.post(() -> focusWidget(wantFocus));
        } catch (Exception e) {
            Log.e(TAG, "form render", e);
            try {
                NvidiatorService s = NvidiatorService.get();
                if (s != null) s.speak(getString(R.string.wx_dialog_failed), true);
            } catch (Throwable ignored) {}
            finish();
        }
    }

    private RadioGroup newRadioGroup() {
        RadioGroup g = new RadioGroup(this);
        g.setOrientation(RadioGroup.VERTICAL);
        // The real Android listener for a radio group: which button became checked.
        g.setOnCheckedChangeListener((rg, checkedId) -> {
            View checked = rg.findViewById(checkedId);
            if (checked instanceof RadioButton) {
                int i = (Integer) checked.getTag();
                sendValue(i, true);
            }
        });
        return g;
    }

    private String stdLabel(String b) {
        switch (b) {
            case "ok": return getString(R.string.wx_ok);
            case "cancel": return getString(R.string.wx_cancel);
            case "apply": return getString(R.string.wx_apply);
            case "close": return getString(R.string.wx_close);
            case "yes": return getString(R.string.wx_yes);
            case "no": return getString(R.string.wx_no);
            default: return b;
        }
    }

    private void put(String kind, View control, View attached) {
        kinds.add(kind);
        widgetViews.add(control);
        View toAdd = attached != null ? attached : control;
        widgetContainers.add(toAdd);
        seeded.add(Integer.MIN_VALUE); // nothing seeded yet
        if (toAdd.getParent() == null) host.addView(toAdd);
        if (!control.isEnabled()) control.setAlpha(0.5f);
    }

    private void seededSelection(int i, int pos) {
        seeded.set(i, pos);
    }

    /** True when this AdapterView callback is just the layout echo of the seeded value. */
    private boolean isEcho(int i, int pos) {
        int s = seeded.get(i);
        if (s == Integer.MIN_VALUE) {
            seeded.set(i, pos);
            return true;
        }
        return s == pos;
    }

    private void addWidget(JSONObject w, int i) {
        String t = w.optString("t");
        String label = w.optString("label");
        boolean enabled = w.optBoolean("enabled", true);
        switch (t) {
            case "label": {
                TextView tv = new TextView(this);
                tv.setTextColor(Ui.FG);
                tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
                tv.setText(label.isEmpty() ? w.optString("value") : label);
                put(t, tv, null);
                break;
            }
            case "divider": {
                View v = new View(this);
                v.setBackgroundColor(Ui.DIM);
                v.setLayoutParams(new LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.MATCH_PARENT, Ui.dp(this, 1)));
                put(t, v, null);
                break;
            }
            case "group": {
                TextView tv = new TextView(this);
                tv.setTextColor(Ui.FG);
                tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17);
                tv.setGravity(Gravity.START);
                tv.setTypeface(null, Typeface.BOLD);
                tv.setText(label);
                put(t, tv, null);
                break;
            }
            case "text":
            case "multiline": {
                EditText et = new EditText(this);
                et.setTextColor(Ui.FG);
                et.setHintTextColor(Ui.DIM);
                et.setText(w.optString("value"));
                if ("multiline".equals(t)) {
                    et.setMinLines(4);
                    et.setMaxLines(12);
                    et.setGravity(Gravity.TOP | Gravity.START);
                    et.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
                    et.setVerticalScrollBarEnabled(true);
                    et.setScrollBarStyle(View.SCROLLBARS_INSIDE_INSET);
                    et.setOverScrollMode(View.OVER_SCROLL_ALWAYS);
                    et.setOnTouchListener((vTouch, event) -> {
                        if (vTouch.canScrollVertically(1) || vTouch.canScrollVertically(-1)) {
                            vTouch.getParent().requestDisallowInterceptTouchEvent(true);
                            if ((event.getAction() & android.view.MotionEvent.ACTION_MASK) == android.view.MotionEvent.ACTION_UP) {
                                vTouch.getParent().requestDisallowInterceptTouchEvent(false);
                            }
                        }
                        return false;
                    });
                } else {
                    et.setSingleLine(true);
                }
                if (w.optBoolean("password", false)) et.setTransformationMethod(PasswordTransformationMethod.getInstance());
                if (w.optBoolean("readonly", false)) et.setKeyListener(null);
                et.setEnabled(enabled);
                et.setContentDescription(label);
                put(t, et, labeledBox(label, et));
                break;
            }
            case "check": {
                CheckBox cb = new CheckBox(this);
                cb.setTextColor(Ui.FG);
                cb.setText(label);
                cb.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17);
                cb.setMinHeight(Ui.dp(this, 48));
                boolean on = w.optBoolean("value", false);
                cb.setChecked(on);
                cb.setEnabled(enabled);
                announceState(cb, label, on);
                cb.setOnCheckedChangeListener((v, checked) -> {
                    announceState(cb, label, checked);
                    sendValue(i, checked);
                });
                put(t, cb, null);
                break;
            }
            case "choice":
            case "combo": {
                boolean editableCombo = "combo".equals(t) && w.optBoolean("editable", false);
                if (editableCombo) {
                    EditText et = new EditText(this);
                    et.setTextColor(Ui.FG);
                    et.setHintTextColor(Ui.DIM);
                    et.setText(w.optString("value"));
                    et.setSingleLine(true);
                    et.setEnabled(enabled);
                    et.setContentDescription(label);
                    put(t, et, labeledBox(label, et));
                } else {
                    List<String> opts = stringList(w.optJSONArray("options"));
                    int sel = spinnerSelection(w, opts);
                    if (sel < 0 && !opts.isEmpty()) sel = 0;
                    choiceOptions.put(i, opts);
                    choiceSelections.put(i, sel);
                    Button btn = new Button(this);
                    btn.setAllCaps(false);
                    btn.setMinHeight(Ui.dp(this, 48));
                    btn.setEnabled(enabled);
                    String curTxt = (sel >= 0 && sel < opts.size()) ? opts.get(sel) : "";
                    String display = label.isEmpty() ? curTxt : (curTxt.isEmpty() ? label : (label + ": " + curTxt));
                    btn.setText(display);
                    btn.setContentDescription(display);
                    btn.setOnClickListener(vBtn -> {
                        List<String> curOpts = choiceOptions.get(i);
                        if (curOpts == null || curOpts.isEmpty()) {
                            NvidiatorService svc = NvidiatorService.get();
                            if (svc != null) svc.speak(getString(R.string.wx_no_options), true);
                            return;
                        }
                        int curSel = choiceSelections.containsKey(i) ? choiceSelections.get(i) : 0;
                        String[] arr = curOpts.toArray(new String[0]);
                        new android.app.AlertDialog.Builder(WxFormActivity.this)
                                .setTitle(label.isEmpty() ? "Select" : label)
                                .setSingleChoiceItems(arr, curSel, (dlg, which) -> {
                                    choiceSelections.put(i, which);
                                    String chosen = (which >= 0 && which < curOpts.size()) ? curOpts.get(which) : "";
                                    String disp = label.isEmpty() ? chosen : (label + ": " + chosen);
                                    btn.setText(disp);
                                    btn.setContentDescription(disp);
                                    sendValue(i, which);
                                    dlg.dismiss();
                                })
                                .setNegativeButton(stdLabel("cancel"), null)
                                .show();
                    });
                    put(t, btn, null);
                }
                break;
            }
            case "datepicker": {
                String initDate = w.optString("value", "");
                if (initDate.isEmpty()) {
                    java.util.Calendar cal = java.util.Calendar.getInstance();
                    initDate = String.format(java.util.Locale.US, "%04d-%02d-%02d",
                            cal.get(java.util.Calendar.YEAR),
                            cal.get(java.util.Calendar.MONTH) + 1,
                            cal.get(java.util.Calendar.DAY_OF_MONTH));
                }
                dateValues.put(i, initDate);
                Button btn = new Button(this);
                btn.setAllCaps(false);
                btn.setMinHeight(Ui.dp(this, 48));
                btn.setEnabled(enabled);
                String disp = getString(R.string.wx_date_fmt, label.isEmpty() ? getString(R.string.wx_select_date) : label, initDate);
                btn.setText(disp);
                btn.setContentDescription(disp);
                btn.setOnClickListener(vBtn -> {
                    java.util.Calendar cal = java.util.Calendar.getInstance();
                    int y = cal.get(java.util.Calendar.YEAR);
                    int m = cal.get(java.util.Calendar.MONTH);
                    int d = cal.get(java.util.Calendar.DAY_OF_MONTH);
                    String cur = dateValues.get(i);
                    if (cur != null && cur.matches("\\d{4}-\\d{2}-\\d{2}")) {
                        try {
                            y = Integer.parseInt(cur.substring(0, 4));
                            m = Integer.parseInt(cur.substring(5, 7)) - 1;
                            d = Integer.parseInt(cur.substring(8, 10));
                        } catch (Exception ignored) {}
                    }
                    new android.app.DatePickerDialog(WxFormActivity.this, (dpView, year, month, dayOfMonth) -> {
                        String iso = String.format(java.util.Locale.US, "%04d-%02d-%02d", year, month + 1, dayOfMonth);
                        dateValues.put(i, iso);
                        String nd = getString(R.string.wx_date_fmt, label.isEmpty() ? getString(R.string.wx_select_date) : label, iso);
                        btn.setText(nd);
                        btn.setContentDescription(nd);
                        sendValue(i, iso);
                    }, y, m, d).show();
                });
                put(t, btn, null);
                break;
            }
            case "list": {
                // Real accessible list rows inside ScrollView (avoids ListView-in-ScrollView
                // accessibility & dark-text bugs so Weather Report search results always show).
                LinearLayout box = new LinearLayout(this);
                box.setOrientation(LinearLayout.VERTICAL);
                List<String> opts = stringList(w.optJSONArray("options"));
                boolean multi = w.optBoolean("multi", false);
                listMulti.put(i, multi);
                if (!label.isEmpty()) {
                    TextView tv = new TextView(this);
                    tv.setTextColor(Ui.DIM);
                    tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
                    tv.setText(label);
                    box.addView(tv);
                }
                LinearLayout rowsBox = new LinearLayout(this);
                rowsBox.setOrientation(LinearLayout.VERTICAL);
                if (!label.isEmpty()) rowsBox.setContentDescription(label);
                Set<Integer> selSet = parseListSelection(w, multi);
                populateListRows(rowsBox, i, opts, multi, selSet, enabled);
                box.addView(rowsBox);
                put(t, rowsBox, box);
                kinds.set(kinds.size() - 1, "listbox");
                break;
            }
            case "lv": {
                // A report list (wx.ListCtrl): rows, real AdapterView.OnItemClickListener,
                // the row number rides to Python as the activated item.
                LinearLayout box = new LinearLayout(this);
                box.setOrientation(LinearLayout.VERTICAL);
                List<String> opts = stringList(w.optJSONArray("options"));
                if (!label.isEmpty()) {
                    TextView tv = new TextView(this);
                    tv.setTextColor(Ui.DIM);
                    tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
                    tv.setText(label);
                    box.addView(tv);
                }
                ListView lv = new ListView(this);
                lv.setAdapter(new ArrayAdapter<>(this,
                        android.R.layout.simple_list_item_activated_1, opts));
                int rowH = listHeight(opts.size());
                if (!label.isEmpty()) lv.setContentDescription(label);
                lv.setLayoutParams(new ViewGroup.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, rowH));
                lv.setChoiceMode(ListView.CHOICE_MODE_SINGLE);
                int sel = w.optInt("value", -1);
                if (sel >= 0 && sel < opts.size()) lv.setItemChecked(sel, true);
                seededSelection(i, sel);
                lv.setOnItemClickListener(new AdapterView.OnItemClickListener() {
                    @Override public void onItemClick(AdapterView<?> p, View v, int pos, long id) {
                        lv.setItemChecked(pos, true);
                        sendAction("{\"kind\":\"lv\",\"i\":" + i + ",\"row\":" + pos + "}");
                    }
                });
                lv.setEnabled(enabled);
                box.addView(lv);
                put(t, box, null);
                kinds.set(kinds.size() - 1, "lvbox");
                break;
            }
            case "tree": {
                LinearLayout box = new LinearLayout(this);
                box.setOrientation(LinearLayout.VERTICAL);
                List<String> opts = stringList(w.optJSONArray("options"));
                treeIds.put(i, w.optJSONArray("ids"));
                if (!label.isEmpty()) {
                    TextView tv = new TextView(this);
                    tv.setTextColor(Ui.DIM);
                    tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
                    tv.setText(label);
                    box.addView(tv);
                }
                ListView lv = new ListView(this);
                lv.setAdapter(new ArrayAdapter<>(this,
                        android.R.layout.simple_list_item_activated_1, opts));
                if (!label.isEmpty()) lv.setContentDescription(label);
                lv.setLayoutParams(new ViewGroup.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, listHeight(opts.size())));
                lv.setChoiceMode(ListView.CHOICE_MODE_SINGLE);
                int tsel = w.optInt("value", -1);
                if (tsel >= 0 && tsel < opts.size()) lv.setItemChecked(tsel, true);
                lv.setOnItemClickListener(new AdapterView.OnItemClickListener() {
                    @Override public void onItemClick(AdapterView<?> p, View v, int pos, long id) {
                        JSONArray cur = treeIds.get(i);
                        int itemId = cur != null && pos < cur.length() ? cur.optInt(pos, -1) : -1;
                        lv.setItemChecked(pos, true);
                        sendAction("{\"kind\":\"tree\",\"i\":" + i + ",\"item\":" + itemId + "}");
                    }
                });
                lv.setEnabled(enabled);
                box.addView(lv);
                put(t, box, null);
                kinds.set(kinds.size() - 1, "treebox");
                break;
            }
            case "radiobox": {
                // A real RadioGroup: the label above, the options as radio buttons under it,
                // and the group's own Android listener reporting which one got checked.
                RadioGroup rg = new RadioGroup(this);
                rg.setOrientation(RadioGroup.VERTICAL);
                List<String> rOpts = stringList(w.optJSONArray("options"));
                int rSel = -1;
                Object rVal = w.opt("value");
                if (rVal instanceof Integer) rSel = (Integer) rVal;
                for (int k = 0; k < rOpts.size(); k++) {
                    RadioButton rb = new RadioButton(this);
                    rb.setTextColor(Ui.FG);
                    rb.setText(rOpts.get(k));
                    rb.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17);
                    rb.setMinHeight(Ui.dp(this, 44));
                    rb.setId(k + 1);
                    rb.setEnabled(enabled);
                    rb.setContentDescription(rOpts.get(k));
                    rg.addView(rb);
                    if (k == rSel) rb.setChecked(true);
                }
                seededSelection(i, rSel);
                rg.setOnCheckedChangeListener((g, checkedId) -> {
                    if (isEcho(i, checkedId - 1)) return;
                    sendValue(i, checkedId - 1);
                });
                rg.setEnabled(enabled);
                put(t, rg, labeledBox(label, rg));
                break;
            }
            case "toggle": {
                ToggleButton tb = new ToggleButton(this);
                tb.setTextOn(label);
                tb.setTextOff(label);
                boolean on = w.optBoolean("value", false);
                tb.setChecked(on);
                tb.setEnabled(enabled);
                announceState(tb, label, on);
                tb.setOnCheckedChangeListener((v, checked) -> {
                    announceState(tb, label, checked);
                    sendValue(i, checked);
                });
                put(t, tb, labeledBox(label, tb));
                break;
            }
            case "button": {
                Button btn = new Button(this);
                btn.setText(label);
                btn.setAllCaps(false);
                btn.setMinHeight(Ui.dp(this, 48));
                btn.setEnabled(enabled);
                btn.setContentDescription(label);
                btn.setOnClickListener(v -> sendAction("{\"kind\":\"button\",\"i\":" + i
                        + ",\"values\":" + valuesJson() + "}"));
                put(t, btn, null);
                break;
            }
            case "slider": {
                SeekBar sb = new SeekBar(this);
                sb.setMax(Math.max(1, w.optInt("max", 100)));
                sb.setProgress(w.optInt("value", 0));
                sb.setEnabled(enabled);
                sb.setContentDescription(label + ", " + w.optInt("value", 0));
                // The slider's real Android listener; every move the user makes is sent.
                sb.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
                    @Override public void onProgressChanged(SeekBar s, int p, boolean fromUser) {
                        if (fromUser) {
                            sb.setContentDescription(label + ", " + p);
                            sendValue(i, p);
                        }
                    }
                    @Override public void onStartTrackingTouch(SeekBar s) {}
                    @Override public void onStopTrackingTouch(SeekBar s) {}
                });
                put(t, sb, labeledBox(label, sb));
                break;
            }
            case "spin": {
                LinearLayout box = new LinearLayout(this);
                box.setOrientation(LinearLayout.HORIZONTAL);
                int min = w.optInt("min", 0), max = w.optInt("max", 100);
                boolean isDouble = w.optBoolean("double", false);
                double inc = w.optDouble("inc", 1.0);
                EditText et = new EditText(this);
                et.setTextColor(Ui.FG);
                et.setHintTextColor(Ui.DIM);
                et.setInputType(isDouble
                        ? InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL
                        : InputType.TYPE_CLASS_NUMBER);
                et.setText(isDouble ? trimDouble(w.optDouble("value", 0.0))
                        : String.valueOf(w.optInt("value", 0)));
                et.setSingleLine(true);
                et.setEnabled(enabled);
                et.setContentDescription(label);
                box.addView(et, new LinearLayout.LayoutParams(0,
                        ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
                Button up = new Button(this);
                up.setText("+");
                up.setMinHeight(Ui.dp(this, 44));
                up.setEnabled(enabled);
                up.setOnClickListener(v -> stepSpin(i, et, min, max, inc, 1));
                Button down = new Button(this);
                down.setText("-");
                down.setMinHeight(Ui.dp(this, 44));
                down.setEnabled(enabled);
                down.setOnClickListener(v -> stepSpin(i, et, min, max, inc, -1));
                box.addView(up);
                box.addView(down);
                put(t, box, labeledBox(label, box));
                kinds.set(kinds.size() - 1, "spinbox");
                // keep a direct handle to the EditText for read/write
                spinFields.put(i, et);
                break;
            }
            case "gauge": {
                ProgressBar pb = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
                pb.setMax(Math.max(1, w.optInt("max", 100)));
                pb.setProgress(w.optInt("value", 0));
                put(t, pb, labeledBox(label, pb));
                break;
            }
            default: {
                TextView tv = new TextView(this);
                tv.setTextColor(Ui.DIM);
                tv.setText(label.isEmpty() ? t : label);
                put(t, tv, null);
                break;
            }
        }
    }

    private final java.util.Map<Integer, EditText> spinFields = new java.util.HashMap<>();

    private void stepSpin(int i, EditText et, int min, int max, double inc, int d) {
        double v;
        try {
            v = Double.parseDouble(et.getText().toString().trim());
        } catch (Exception e) {
            v = min;
        }
        v = Math.max(min, Math.min(max, v + d * inc));
        double rounded = Math.round(v * 1000.0) / 1000.0;
        if (rounded == Math.floor(rounded)) {
            et.setText(String.valueOf((int) rounded));
            sendValue(i, (int) rounded);
        } else {
            et.setText(trimDouble(rounded));
            sendValue(i, rounded);
        }
    }

    private static String trimDouble(double v) {
        double r = Math.round(v * 1000.0) / 1000.0;
        return String.valueOf(r);
    }

    private int spinnerSelection(JSONObject w, List<String> opts) {
        if (w.has("value") && w.opt("value") instanceof String) {
            int byText = opts.indexOf(w.optString("value"));
            return byText;
        }
        return w.optInt("value", 0);
    }

    private Set<Integer> parseListSelection(JSONObject w, boolean multi) {
        Set<Integer> selSet = new HashSet<>();
        JSONArray selArr = w.optJSONArray("value");
        if (selArr != null) {
            for (int k = 0; k < selArr.length(); k++) {
                int v = selArr.optInt(k, -1);
                if (v >= 0) selSet.add(v);
            }
        } else {
            int single = w.optInt("value", -1);
            if (single >= 0) selSet.add(single);
        }
        return selSet;
    }

    private void populateListRows(LinearLayout rowsBox, int i, List<String> opts, boolean multi, Set<Integer> selSet, boolean enabled) {
        rowsBox.removeAllViews();
        listItems.put(i, new ArrayList<>(opts));
        Set<Integer> curSel = new HashSet<>(selSet);
        listChecked.put(i, curSel);
        for (int k = 0; k < opts.size(); k++) {
            final int pos = k;
            final String text = opts.get(k);
            if (multi) {
                CheckBox cb = new CheckBox(this);
                cb.setTextColor(Ui.FG);
                cb.setText(text);
                cb.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17);
                cb.setMinHeight(Ui.dp(this, 48));
                cb.setEnabled(enabled);
                cb.setChecked(curSel.contains(pos));
                announceState(cb, text, curSel.contains(pos));
                cb.setOnCheckedChangeListener((btn, checked) -> {
                    Set<Integer> s = listChecked.get(i);
                    if (s == null) { s = new HashSet<>(); listChecked.put(i, s); }
                    if (checked) s.add(pos); else s.remove(pos);
                    announceState(cb, text, checked);
                    JSONArray arr = new JSONArray();
                    List<Integer> sorted = new ArrayList<>(s);
                    java.util.Collections.sort(sorted);
                    for (int idx : sorted) arr.put(idx);
                    sendValue(i, arr);
                });
                rowsBox.addView(cb);
            } else {
                RadioButton rb = new RadioButton(this);
                rb.setTextColor(Ui.FG);
                rb.setText(text);
                rb.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17);
                rb.setMinHeight(Ui.dp(this, 48));
                rb.setEnabled(enabled);
                rb.setChecked(curSel.contains(pos));
                rb.setContentDescription(text);
                rb.setOnClickListener(vRow -> {
                    Set<Integer> s = new HashSet<>();
                    s.add(pos);
                    listChecked.put(i, s);
                    for (int c = 0; c < rowsBox.getChildCount(); c++) {
                        View child = rowsBox.getChildAt(c);
                        if (child instanceof RadioButton) {
                            boolean isThis = (c == pos);
                            ((RadioButton) child).setChecked(isThis);
                            String tRow = c < opts.size() ? opts.get(c) : "";
                            child.setContentDescription(tRow);
                        }
                    }
                    sendValue(i, pos);
                });
                rowsBox.addView(rb);
            }
        }
    }

    private JSONArray checkedPositions(ListView lv) {
        JSONArray out = new JSONArray();
        for (int k = 0; k < lv.getCount(); k++) if (lv.isItemChecked(k)) out.put(k);
        return out;
    }

    /** The description of a widget whose state the platform already speaks.
     *
     * A check box, a toggle and a list row all say whether they are checked, and a radio button says
     * whether it is selected. Writing that into the description as well made every one of them say
     * it twice - "say element roles, checked, check box, checked" - which is the same defect the
     * Settings screen had. The description is the label alone, and the state comes from the widget.
     * It also cannot go stale: an add-on that changes a value no longer leaves a description saying
     * the opposite of what is on the screen. */
    private void announceState(View v, String label, boolean on) {
        if (label == null || label.isEmpty()) return;
        v.setContentDescription(label);
    }

    private void addRadio(RadioGroup group, JSONObject w, int i) {
        RadioButton rb = new RadioButton(this);
        rb.setTextColor(Ui.FG);
        rb.setText(w.optString("label"));
        rb.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17);
        rb.setMinHeight(Ui.dp(this, 44));
        rb.setChecked(w.optBoolean("value", false));
        rb.setEnabled(w.optBoolean("enabled", true));
        rb.setTag(i);
        group.addView(rb);
        kinds.add("radio");
        widgetViews.add(rb);
        widgetContainers.add(rb);
        seeded.add(Integer.MIN_VALUE);
    }

    private LinearLayout labeledBox(String label, View control) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        if (!label.isEmpty()) {
            TextView tv = new TextView(this);
            tv.setTextColor(Ui.DIM);
            tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
            tv.setText(label);
            box.addView(tv);
        }
        box.addView(control);
        return box;
    }

    // --- values and actions -------------------------------------------------------------------

    private static List<String> stringList(JSONArray a) {
        List<String> out = new ArrayList<>();
        if (a != null) for (int i = 0; i < a.length(); i++) out.add(a.optString(i));
        return out;
    }

    /** Every widget's current value, keyed by widget index - what Python applies on OK. */
    private String valuesJson() {
        StringBuilder sb = new StringBuilder("{");
        boolean first = true;
        for (int i = 0; i < kinds.size(); i++) {
            Object value = readValue(i);
            if (value == null) continue;
            if (!first) sb.append(',');
            first = false;
            sb.append('"').append(i).append("\":");
            if (value instanceof Integer || value instanceof Boolean) sb.append(value);
            else if (value instanceof JSONArray) sb.append(value);
            else sb.append('"').append(escape(String.valueOf(value))).append('"');
        }
        return sb.append('}').toString();
    }

    private Object readValue(int i) {
        try {
            String kind = kinds.get(i);
            View v = widgetViews.get(i);
            if ("datepicker".equals(kind)) {
                String dv = dateValues.get(i);
                return dv != null ? dv : "";
            }
            if ("spinbox".equals(kind) || "spin".equals(kind)) {
                EditText et = spinFields.containsKey(i) ? spinFields.get(i)
                        : (v instanceof EditText ? (EditText) v : null);
                if (et == null) return 0;
                String text = et.getText().toString().trim();
                if (text.contains(".")) {
                    try {
                        return Double.parseDouble(text);
                    } catch (Exception e) {
                        return 0.0;
                    }
                }
                try {
                    return Integer.parseInt(text);
                } catch (Exception e) {
                    return 0;
                }
            }
            if ("radiobox".equals(kind)) {
                RadioGroup rg = (RadioGroup) v;
                int checkedId = rg.getCheckedRadioButtonId();
                return checkedId > 0 ? checkedId - 1 : -1;
            }
            if ("listbox".equals(kind) || "list".equals(kind)) {
                boolean multi = Boolean.TRUE.equals(listMulti.get(i));
                Set<Integer> selSet = listChecked.get(i);
                if (multi) {
                    JSONArray out = new JSONArray();
                    if (selSet != null) {
                        List<Integer> sorted = new ArrayList<>(selSet);
                        java.util.Collections.sort(sorted);
                        for (int idx : sorted) out.put(idx);
                    }
                    return out;
                }
                if (selSet != null && !selSet.isEmpty()) {
                    return selSet.iterator().next();
                }
                return -1;
            }
            switch (kind) {
                case "text": case "multiline":
                    return ((EditText) v).getText().toString();
                case "check":
                    return ((CheckBox) v).isChecked();
                case "choice": case "combo":
                    if (choiceSelections.containsKey(i)) return choiceSelections.get(i);
                    if (v instanceof Spinner) return ((Spinner) v).getSelectedItemPosition();
                    if (v instanceof EditText) return ((EditText) v).getText().toString();
                    return 0;
                case "datepicker":
                    return dateValues.containsKey(i) ? dateValues.get(i) : "";
                case "slider":
                    return ((SeekBar) v).getProgress();
                case "radio":
                    return ((RadioButton) v).isChecked();
                case "toggle":
                    return ((ToggleButton) v).isChecked();
                default:
                    return null; // labels, dividers, gauges, buttons' own rows carry no value
            }
        } catch (Exception e) {
            return null;
        }
    }

    /** A results list is tall enough to read a few rows, however many it has now. */
    private int listHeight(int rows) {
        return Ui.dp(this, 48) * Math.max(4, Math.min(rows, 8));
    }

    private static boolean sameTexts(ListView lv, List<String> opts) {
        if (lv.getCount() != opts.size()) return false;
        for (int k = 0; k < opts.size(); k++) {
            Object o = lv.getItemAtPosition(k);
            if (o == null || !opts.get(k).equals(o.toString())) return false;
        }
        return true;
    }

    /** Moves focus to a widget the add-on asked for (a results list that just filled in) and
     * says what is there: its name, how many rows, and the selected row. */
    private void focusWidget(int i) {
        try {
            if (i < 0 || i >= widgetViews.size()) return;
            View v = widgetViews.get(i);
            if (v == null) return;
            ListView lv = v instanceof ListView ? (ListView) v
                    : (v instanceof ViewGroup ? findList((ViewGroup) v) : null);
            String said = "";
            if (lv != null) {
                int sel = lv.getCheckedItemPosition();
                if (sel < 0 || sel >= lv.getCount()) sel = lv.getCount() > 0 ? 0 : -1;
                if (sel >= 0) {
                    lv.setSelection(sel);
                    lv.smoothScrollToPosition(sel);
                }
                lv.requestFocus();
                CharSequence d = lv.getContentDescription();
                said = (d != null ? d + ", " : "") + getString(R.string.wx_items_fmt, lv.getCount());
                if (sel >= 0) said += ". " + lv.getItemAtPosition(sel);
                lv.sendAccessibilityEvent(android.view.accessibility.AccessibilityEvent.TYPE_VIEW_FOCUSED);
            } else {
                v.requestFocus();
                v.sendAccessibilityEvent(android.view.accessibility.AccessibilityEvent.TYPE_VIEW_FOCUSED);
            }
            if (!said.isEmpty()) {
                NvidiatorService svc = NvidiatorService.get();
                if (svc != null) svc.speak(said, false);
            }
        } catch (Throwable ignored) {
        }
    }

    private ListView findList(ViewGroup g) {
        for (int k = 0; k < g.getChildCount(); k++) {
            View c = g.getChildAt(k);
            if (c instanceof ListView) return (ListView) c;
            if (c instanceof ViewGroup) {
                ListView r = findList((ViewGroup) c);
                if (r != null) return r;
            }
        }
        return null;
    }

    private static String escape(String s) {
        return s.replace("\\", "\\\\").replace("\"", "\\\"").replace("\n", "\\n");
    }

    private void sendValue(int i, Object value) {
        StringBuilder sb = new StringBuilder("{\"kind\":\"value\",\"i\":").append(i)
                .append(",\"value\":");
        if (value instanceof Integer || value instanceof Boolean) sb.append(value);
        else if (value instanceof JSONArray) sb.append(value);
        else sb.append('"').append(escape(String.valueOf(value))).append('"');
        sendAction(sb.append('}').toString());
    }

    private void sendStd(String b) {
        sendAction("{\"kind\":\"std\",\"b\":\"" + b + "\",\"values\":" + valuesJson() + "}");
        // The close-family buttons must never leave a stuck dialog: even if Python is
        // busy or the add-on's handler raised, the screen closes itself right after
        // the action reached it (Python runs the handler first, inside sendAction).
        if ("cancel".equals(b) || "close".equals(b)
                || "yes".equals(b) || "no".equals(b)) {
            final String tok = token;
            final View col = column;
            if (col != null) col.postDelayed(this::finishIfStillOpen, 1200);
        }
    }

    /** The form the user is looking at: set while resumed, cleared when it dies. */
    private static final AtomicReference<WxFormActivity> top = new AtomicReference<>();

    @Override
    protected void onResume() {
        super.onResume();
        top.set(this);
    }

    /** One-finger swipe up/down on a focused slider adjusts it, like NVDA on the
     * desktop. Answers whether a slider was adjusted, so the service knows whether
     * the gesture was consumed. */
    static boolean adjustSlider(String key) {
        WxFormActivity a = top.get();
        if (a == null || a.isFinishing()) return false;
        SeekBar focused = null;
        int index = -1;
        for (int i = 0; i < a.widgetViews.size(); i++) {
            View v = a.widgetViews.get(i);
            if (v instanceof SeekBar && (v.isFocused() || v.hasFocus())) {
                focused = (SeekBar) v;
                index = i;
                break;
            }
        }
        if (focused == null) return false;
        int step = Math.max(1, focused.getMax() / 20);
        int now = focused.getProgress();
        int next = "swipeUp".equals(key) ? now + step : now - step;
        next = Math.max(0, Math.min(focused.getMax(), next));
        focused.setProgress(next);
        focused.setContentDescription(
                focused.getContentDescription() != null
                        && focused.getContentDescription().toString().contains(", ")
                        ? focused.getContentDescription().toString().substring(0,
                                focused.getContentDescription().toString().lastIndexOf(", ") + 2) + next
                        : String.valueOf(next));
        a.sendValue(index, next);
        return true;
    }

    private void finishIfStillOpen() {
        if (!isFinishing()) finish();
    }

    private void sendAction(String action) {
        final String token = this.token;
        NvidiatorService s = NvidiatorService.get();
        if (s == null) return;
        s.runFormAction(() -> {
            try {
                NvdaPy.module("wx").callAttr("_formAction", token, action);
            } catch (Throwable t) {
                Log.e(TAG, "form action", t);
            }
        });
    }

    @Override
    public void onBackPressed() {
        // The back gesture closes the dialog. Always. Python is told afterwards so its
        // state stays honest, but the screen never waits for Python.
        final String action = "{\"kind\":\"dismiss\",\"values\":" + valuesJson() + "}";
        final String tok = token;
        if (tok != null && !tok.isEmpty()) closedByPython.add(tok);
        NvidiatorService s = NvidiatorService.get();
        if (s != null) s.runFormAction(() -> {
            try {
                NvdaPy.module("wx").callAttr("_formAction", tok, action);
            } catch (Throwable ignored) {}
        });
        closeToken(tok);
    }

    // --- live updates from the add-on ---------------------------------------------------------

    private void applyUpdate(String payload) {
        try {
            JSONObject p = new JSONObject(payload);
            String pTok = p.optString("token");
            if (!pTok.equals(token)) {
                if (stackPayloads.containsKey(pTok)) stackPayloads.put(pTok, payload);
                return;
            }
            currentPayload = payload;
            JSONArray widgets = p.optJSONArray("widgets");
            if (widgets == null || widgets.length() != kinds.size()) {
                render(payload);
                return;
            }
            for (int i = 0; i < widgets.length(); i++) {
                JSONObject w = widgets.optJSONObject(i);
                if (w != null) writeValue(i, w);
            }
            final int wantFocus = p.optInt("focus", -1);
            if (wantFocus >= 0) column.post(() -> focusWidget(wantFocus));
        } catch (Exception e) {
            render(payload);
        }
    }

    private void writeValue(int i, JSONObject w) {
        try {
            String kind = kinds.get(i);
            View v = widgetViews.get(i);
            if (i < widgetContainers.size() && widgetContainers.get(i) != null) {
                boolean show = w.optBoolean("shown", true) && !w.optBoolean("decorative", false);
                widgetContainers.get(i).setVisibility(show ? View.VISIBLE : View.GONE);
                widgetContainers.get(i).setImportantForAccessibility(show
                        ? View.IMPORTANT_FOR_ACCESSIBILITY_AUTO
                        : View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
            }
            if (v != null && w.has("enabled")) {
                boolean en = w.optBoolean("enabled", true);
                v.setEnabled(en);
                v.setAlpha(en ? 1.0f : 0.5f);
            }
            if ("spinbox".equals(kind) || "spin".equals(kind)) {
                EditText et = spinFields.containsKey(i) ? spinFields.get(i)
                        : (v instanceof EditText ? (EditText) v : null);
                if (et != null) {
                    if (w.optBoolean("double", false)) et.setText(trimDouble(w.optDouble("value", 0.0)));
                    else et.setText(String.valueOf(w.optInt("value", 0)));
                }
                return;
            }
            if ("radiobox".equals(kind)) {
                RadioGroup rg = (RadioGroup) v;
                int sel = -1;
                Object rv = w.opt("value");
                if (rv instanceof Integer) sel = (Integer) rv;
                seededSelection(i, sel);
                if (sel >= 0) rg.check(sel + 1);
                return;
            }
            if ("treebox".equals(kind)) {
                ListView lv = v instanceof ListView ? (ListView) v : findList((ViewGroup) v);
                if (lv == null) return;
                JSONArray opts = w.optJSONArray("options");
                treeIds.put(i, w.optJSONArray("ids"));
                if (opts != null && !sameTexts(lv, stringList(opts))) {
                    List<String> list = stringList(opts);
                    lv.setAdapter(new ArrayAdapter<>(this,
                            android.R.layout.simple_list_item_activated_1, list));
                    ViewGroup.LayoutParams lp = lv.getLayoutParams();
                    if (lp != null) { lp.height = listHeight(list.size()); lv.setLayoutParams(lp); }
                }
                int tsel = w.optInt("value", -1);
                lv.clearChoices();
                if (tsel >= 0 && tsel < lv.getCount()) lv.setItemChecked(tsel, true);
                return;
            }
            if ("listbox".equals(kind) || "list".equals(kind)) {
                if (v instanceof LinearLayout) {
                    LinearLayout rowsBox = (LinearLayout) v;
                    boolean multi = w.optBoolean("multi", Boolean.TRUE.equals(listMulti.get(i)));
                    listMulti.put(i, multi);
                    boolean en = w.optBoolean("enabled", true);
                    List<String> opts = stringList(w.optJSONArray("options"));
                    List<String> prev = listItems.get(i);
                    boolean changed = prev == null || !prev.equals(opts);
                    Set<Integer> selSet = parseListSelection(w, multi);
                    populateListRows(rowsBox, i, opts, multi, selSet, en);
                    if (changed && !opts.isEmpty() && !"Searching...".equals(opts.get(0))) {
                        final String firstRow = opts.get(0);
                        final int count = opts.size();
                        column.post(() -> {
                            if (rowsBox.getChildCount() > 0) {
                                View first = rowsBox.getChildAt(0);
                                first.requestFocus();
                                first.sendAccessibilityEvent(android.view.accessibility.AccessibilityEvent.TYPE_VIEW_FOCUSED);
                            }
                            NvidiatorService svc = NvidiatorService.get();
                            if (svc != null) svc.speak(getString(R.string.wx_results_fmt, count, firstRow), false);
                        });
                    }
                }
                return;
            }
            if ("lvbox".equals(kind)) {
                ListView lv = v instanceof ListView ? (ListView) v : findList((ViewGroup) v);
                if (lv == null) return;
                if (w.has("enabled")) {
                    boolean en = w.optBoolean("enabled", true);
                    lv.setEnabled(en);
                    lv.setAlpha(en ? 1.0f : 0.5f);
                }
                JSONArray opts = w.optJSONArray("options");
                boolean changed = false;
                if (opts != null && !sameTexts(lv, stringList(opts))) {
                    List<String> list = stringList(opts);
                    lv.setAdapter(new ArrayAdapter<>(this,
                            "lvbox".equals(kind) ? android.R.layout.simple_list_item_activated_1
                                    : android.R.layout.simple_list_item_checked, list));
                    ViewGroup.LayoutParams lp = lv.getLayoutParams();
                    if (lp != null) { lp.height = listHeight(list.size()); lv.setLayoutParams(lp); }
                    lv.invalidateViews();
                    lv.requestLayout();
                    if (v != null) v.requestLayout();
                    changed = !list.isEmpty() && !"Searching...".equals(list.get(0));
                }
                if ("listbox".equals(kind)) {
                    boolean multi = w.optBoolean("multi", false);
                    JSONArray selArr = w.optJSONArray("value");
                    int single = w.optInt("value", -1);
                    Set<Integer> selSet = new HashSet<>();
                    if (multi && selArr != null) {
                        for (int k = 0; k < selArr.length(); k++) selSet.add(selArr.optInt(k, -1));
                    } else if (single >= 0) {
                        selSet.add(single);
                    }
                    for (int k = 0; k < lv.getCount(); k++) lv.setItemChecked(k, selSet.contains(k));
                    seededSelection(i, single);
                } else if ("lvbox".equals(kind)) {
                    int sel = w.optInt("value", -1);
                    for (int k = 0; k < lv.getCount(); k++) lv.setItemChecked(k, k == sel);
                    seededSelection(i, sel);
                }
                if (changed) column.post(() -> focusWidget(i));
                return;
            }
            switch (kind) {
                case "text": case "multiline":
                    ((EditText) v).setText(w.optString("value"));
                    break;
                case "check": {
                    CheckBox cb = (CheckBox) v;
                    cb.setChecked(w.optBoolean("value", false));
                    break;
                }
                case "choice":
                    if (v instanceof Button) {
                        List<String> opts = stringList(w.optJSONArray("options"));
                        if (!opts.isEmpty()) choiceOptions.put(i, opts);
                        int sel = spinnerSelection(w, opts.isEmpty() ? choiceOptions.getOrDefault(i, new ArrayList<>()) : opts);
                        if (sel >= 0) choiceSelections.put(i, sel);
                        List<String> curOpts = choiceOptions.getOrDefault(i, new ArrayList<>());
                        String curTxt = (sel >= 0 && sel < curOpts.size()) ? curOpts.get(sel) : "";
                        String lbl = w.optString("label", "");
                        String disp = lbl.isEmpty() ? curTxt : (curTxt.isEmpty() ? lbl : (lbl + ": " + curTxt));
                        ((Button) v).setText(disp);
                        v.setContentDescription(disp);
                    } else if (v instanceof Spinner) {
                        Spinner sp = (Spinner) v;
                        JSONArray opts = w.optJSONArray("options");
                        if (opts != null && opts.length() != sp.getCount()) {
                            sp.setAdapter(new ArrayAdapter<>(this,
                                    android.R.layout.simple_spinner_dropdown_item,
                                    stringList(opts)));
                        }
                        int sel = spinnerSelection(w, stringList(opts));
                        seededSelection(i, sel);
                        if (sel >= 0 && sel < sp.getCount()) sp.setSelection(sel);
                    }
                    break;
                case "combo":
                    if (v instanceof EditText) ((EditText) v).setText(w.optString("value"));
                    else if (v instanceof Spinner) {
                        Spinner sp = (Spinner) v;
                        List<String> opts = stringList(w.optJSONArray("options"));
                        if (!opts.isEmpty() && opts.size() != sp.getCount()) {
                            sp.setAdapter(new ArrayAdapter<>(this,
                                    android.R.layout.simple_spinner_dropdown_item, opts));
                        }
                        int sel = opts.indexOf(w.optString("value"));
                        seededSelection(i, sel);
                        if (sel >= 0 && sel < sp.getCount()) sp.setSelection(sel);
                    }
                    break;
                case "slider": {
                    SeekBar sb = (SeekBar) v;
                    int val = w.optInt("value", 0);
                    seededSelection(i, val);
                    sb.setProgress(val);
                    break;
                }
                case "toggle": {
                    ToggleButton tb = (ToggleButton) v;
                    tb.setChecked(w.optBoolean("value", false));
                    break;
                }
                default:
                    break; // lists keep the user's place; labels carry no value
            }
        } catch (Exception ignored) {
        }
    }
}
