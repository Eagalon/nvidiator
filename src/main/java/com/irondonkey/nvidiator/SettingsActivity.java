// Nvidiator Android: NVDA Settings, with NVDA's own panel names and labels
// (gui/settingsDialogs.py). Only settings that work on Android are shown. Short notes under
// some settings explain the Android side; those notes are our addition.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.app.Activity;
import android.content.SharedPreferences;
import android.content.Intent;
import android.util.Log;
import android.os.Bundle;
import android.speech.tts.TextToSpeech;
import android.util.TypedValue;
import android.view.View;
import android.view.ViewGroup;
import android.widget.AdapterView;
import android.widget.ArrayAdapter;
import android.widget.CheckBox;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.SeekBar;
import android.widget.Spinner;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

public class SettingsActivity extends Activity {
    private SharedPreferences prefs;
    private Spinner voiceSpinner;
    private TextToSpeech probe;

    private String t(String k) { return UiText.get(this, k); }

    // Python answers are fetched on a worker thread, never on the screen thread, and each
    // answer has a time limit. A slow add-on can only make a list come back empty; it can
    // no longer hold the settings screen.
    private String langsJson = "[]", synthJson = "[]", panelsJson = "[]";
    private static final java.util.concurrent.ExecutorService PY_WORKER =
            java.util.concurrent.Executors.newCachedThreadPool(r -> {
                Thread th = new Thread(r, "settings-python");
                th.setDaemon(true);
                return th;
            });
    private boolean built = false;
    /** Set by the debug door only: an add-on panel title to open as soon as the list is built. */
    static final String EXTRA_PANEL = "openAddonPanel";

    private static String guarded(java.util.concurrent.Callable<String> c, long ms, String fallback) {
        java.util.concurrent.Future<String> f = PY_WORKER.submit(c);
        try {
            String r = f.get(ms, java.util.concurrent.TimeUnit.MILLISECONDS);
            return r == null ? fallback : r;
        } catch (Throwable t) {
            f.cancel(true);
            return fallback;
        }
    }

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        prefs = Prefs.get(this);
        Ui.page(this, t("settingsTitle"));
        // A panel that was being opened when the app froze never finished. Skip it from now on.
        String pending = prefs.getString("panelOpening", "");
        if (!pending.isEmpty()) {
            java.util.Set<String> skip = new java.util.HashSet<>(prefs.getStringSet("panelsSkipped", new java.util.HashSet<>()));
            skip.add(pending);
            prefs.edit().putStringSet("panelsSkipped", skip).putString("panelOpening", "").apply();
        }
        new Thread(() -> {
            NvdaPy.ensure(this);
            langsJson = guarded(NvdaPy::languages, 6000, "[]");
            synthJson = guarded(NvdaPy::synthList, 6000, "[]");
            panelsJson = guarded(NvdaPy::addonSettingsPanels, 6000, "[]");
            runOnUiThread(() -> {
                if (isFinishing() || built) return;
                built = true;
                try {
                    build();
                } catch (Throwable th) {
                    Log.w("Settings", "build failed", th);
                }
            });
        }, "settings-load").start();
    }

    private void changed() {
        NvidiatorService s = NvidiatorService.get();
        if (s != null) s.reloadSettings();
    }

    private void build() {
        // v0.2: NVDA's settings categories. The list of categories comes first; choosing one shows
        // its panel, and Back returns to the list.
        root = Ui.page(this, t("settingsTitle"));
        cats = new LinearLayout(this);
        cats.setOrientation(LinearLayout.VERTICAL);
        root.addView(cats);
        sections.clear();
        LinearLayout col;

        // General
        col = section(t("panelGeneral"));
        List<String> codes = new ArrayList<>(), names = new ArrayList<>();
        codes.add("");
        names.add(getString(R.string.user_default_language));
        try {
            JSONArray langs = new JSONArray(langsJson);
            for (int i = 0; i < langs.length(); i++) {
                String code = langs.getJSONArray(i).getString(0);
                codes.add(code);
                Locale l = Locale.forLanguageTag(code.replace('_', '-'));
                String dn = l.getDisplayName(l);
                names.add((dn.isEmpty() ? code : Character.toUpperCase(dn.charAt(0)) + dn.substring(1)) + ", " + code);
            }
        } catch (Exception ignored) {}
        // What the core gave us, before anything is added to it: 0 means the list came back empty,
        // which is the case that used to cost people their language. Read back by the device test.
        int fromCore = codes.size() - 1;
        // A list that came back empty must not cost anybody their language: the saved code is put
        // into the list and shown, and the spinner's own initial callback is not a choice.
        String savedLang = prefs.getString(Prefs.LANGUAGE, "");
        int langRow = SpinnerChoice.indexOfOrAdd(codes, names, savedLang,
                savedLang.isEmpty() ? getString(R.string.user_default_language) : savedLang);
        spinner(col, t("language"), names, langRow, i -> {
            String code = codes.get(i);
            if (!SpinnerChoice.isChange(code, prefs.getString(Prefs.LANGUAGE, ""))) return;
            prefs.edit().putString(Prefs.LANGUAGE, code).apply();
            NvidiatorService s = NvidiatorService.get();
            if (s != null) s.setLanguage(code);
            else new Thread(() -> NvdaPy.setLanguage(this, code)).start();
            UiText.invalidate();
        });
        Log.i("Settings", "SETTINGS-BUILT: fromCore=" + fromCore + " saved=" + savedLang
                + " shown=" + (langRow >= 0 && langRow < codes.size() ? codes.get(langRow) : "?"));
        Ui.text(this, col, getString(R.string.note_language));
        check(col, t("playStartExitSounds"), Prefs.SOUNDS, true);
        // The notice about the reader being switched off. On unless the person turns it off: the
        // person it is for has just lost their speech, and somebody who turns the reader on and off
        // all day can silence it here.
        check(col, getString(R.string.reader_guard_label), Prefs.READER_GUARD, true);

        // Speech
        col = section(t("panelSpeech"));
        buildSynthChooser(col);
        buildVoiceChooser(col);
        slider(col, t("rate"), Prefs.RATE, 50);
        slider(col, t("pitch"), Prefs.PITCH, 50);
        slider(col, t("volume"), Prefs.VOLUME, 100);
        check(col, getString(R.string.set_usage_hints), "usageHints", false);
        check(col, getString(R.string.set_speak_before_reader), Prefs.SPEAK_BEFORE_READER, true);
        List<String> levelNames = new ArrayList<>();
        final int[] levels = {0, 100, 200, 300};
        int cur = 1;
        for (int i = 0; i < levels.length; i++) {
            levelNames.add(t("symbolLevel" + levels[i]));
            if (levels[i] == Prefs.symbolLevel(this)) cur = i;
        }
        spinner(col, t("symbolLevel"), levelNames, cur, i -> { prefs.edit().putInt(Prefs.SYMBOL_LEVEL, levels[i]).apply(); changed(); });
        final String[] modes = {"talk", "beeps", "off"};
        List<String> modeNames = new ArrayList<>();
        int curMode = 0;
        for (int i = 0; i < modes.length; i++) {
            modeNames.add(t("mode" + Character.toUpperCase(modes[i].charAt(0)) + modes[i].substring(1)));
            if (modes[i].equals(Prefs.speechMode(this))) curMode = i;
        }
        spinner(col, t("speechMode"), modeNames, curMode, i -> prefs.edit().putString(Prefs.SPEECH_MODE, modes[i]).apply());
        check(col, getString(R.string.set_rate_boost), Prefs.RATE_BOOST, false);
        Ui.text(this, col, getString(R.string.set_capitals_heading));
        check(col, getString(R.string.set_say_cap), Prefs.SAY_CAP, false);
        check(col, getString(R.string.set_beep_caps), Prefs.BEEP_CAPS, false);
        slider(col, getString(R.string.set_cap_pitch), Prefs.CAP_PITCH, 30);
        check(col, getString(R.string.set_interrupt_typed), Prefs.INTERRUPT_TYPED, true);
        check(col, getString(R.string.set_lock_announce), Prefs.LOCK_ANNOUNCE, true);
        check(col, getString(R.string.set_power_announce), Prefs.POWER_ANNOUNCE, true);
        Ui.button(this, col, getString(R.string.settings_dict_add), v -> dictAdd());
        Ui.button(this, col, getString(R.string.settings_dict_remove), v -> dictList());

        // Keyboard
        col = section(t("panelKeyboard"));
        Ui.text(this, col, t("selectModifiers"));
        check(col, "Insert", Prefs.KEY_INSERT, true);
        check(col, "Caps Lock", Prefs.KEY_CAPSLOCK, true);
        Ui.text(this, col, getString(R.string.note_keyboard));
        List<String> echo = new ArrayList<>();
        echo.add(t("echoOff"));
        echo.add(t("echoAlways"));
        spinner(col, t("typedChars"), echo, Prefs.typedChars(this) ? 1 : 0, i -> { prefs.edit().putBoolean(Prefs.TYPED_CHARS, i == 1).apply(); changed(); });
        check(col, getString(R.string.set_speak_command_keys), Prefs.SPEAK_COMMAND_KEYS, false);
        spinner(col, t("typedWords"), echo, Prefs.typedWords(this) ? 1 : 0, i -> { prefs.edit().putBoolean(Prefs.TYPED_WORDS, i == 1).apply(); changed(); });

        // Braille keyboard (our addition). Android only lets an app choose a keyboard the user has
        // switched on in the phone's own settings, and only the user can switch it on, so the
        // section offers both steps rather than pretending one of them is not needed.
        col = section(getString(R.string.braille_heading));
        Ui.text(this, col, getString(R.string.braille_settings_note));
        Ui.button(this, col, getString(R.string.braille_enable), v -> {
            try {
                startActivity(new Intent(android.provider.Settings.ACTION_INPUT_METHOD_SETTINGS));
            } catch (Throwable t) {
                say(getString(R.string.braille_settings_missing));
            }
        });
        check(col, getString(R.string.braille_contracted), Prefs.BRAILLE_CONTRACTED, false);
        Ui.text(this, col, getString(R.string.braille_contracted_note));
        Ui.button(this, col, getString(R.string.braille_switch), v -> {
            try {
                android.view.inputmethod.InputMethodManager imm = (android.view.inputmethod.InputMethodManager)
                        getSystemService(INPUT_METHOD_SERVICE);
                if (imm != null) imm.showInputMethodPicker();
            } catch (Throwable t) {
                say(getString(R.string.braille_settings_missing));
            }
        });

        // Object Presentation
        col = section(t("panelObjectPresentation"));
        check(col, t("reportNotifications"), Prefs.NOTIFICATIONS, false);
        check(col, t("reportPosition"), Prefs.REPORT_POSITION, true);
        check(col, t("reportDescriptions"), Prefs.REPORT_DESCRIPTIONS, true);
        List<String> progress = new ArrayList<>();
        progress.add(t("progressOff"));
        progress.add(t("progressBeep"));
        spinner(col, t("progressOutput"), progress, Prefs.progressBeeps(this) ? 1 : 0, i -> prefs.edit().putBoolean(Prefs.PROGRESS_BEEPS, i == 1).apply());
        check(col, t("reportDynamic"), Prefs.REPORT_DYNAMIC, true);
        check(col, getString(R.string.report_containers), Prefs.REPORT_CONTAINERS, true);

        // Document formatting (2.5)
        col = section(getString(R.string.set_formatting_heading));
        check(col, getString(R.string.set_report_headings), Prefs.REPORT_HEADINGS, true);
        check(col, getString(R.string.set_report_links), Prefs.REPORT_LINKS, true);
        check(col, getString(R.string.set_report_tooltips), Prefs.REPORT_TOOLTIPS, true);
        Ui.text(this, col, getString(R.string.set_formatting_note));

        // Browse Mode
        col = section(t("panelBrowseMode"));
        check(col, getString(R.string.set_auto_scroll), Prefs.AUTO_SCROLL, true);
        check(col, t("modeAudio"), Prefs.MODE_SOUNDS, true);
        check(col, getString(R.string.single_letter_nav), Prefs.QUICK_NAV, true);
        Ui.text(this, col, getString(R.string.note_quick_nav));

        // Touch Interaction
        col = section(t("panelTouch"));
        check(col, t("touchTyping"), Prefs.LIFT_TO_TYPE, true);
        check(col, getString(R.string.set_tap_interrupt), Prefs.TAP_INTERRUPT, true);
        if (android.os.Build.VERSION.SDK_INT >= 33) check(col, getString(R.string.set_split_tap), Prefs.SPLIT_TAP, false);
        Ui.text(this, col, getString(R.string.note_touch_typing));

        // Navigation wrapping: the end of a list is never a dead end (our addition).
        check(col, getString(R.string.nav_wrap_label), "navWrap", true);
        // Its own switch, because it is the one line that repeats on every item of a list.
        check(col, getString(R.string.list_position_label), "listPosition", true);
        Ui.text(this, col, getString(R.string.nav_wrap_note));

        // Which volume stream NVDA speaks and plays on (our addition). The change is
        // spoken, so the switch answers back.
        CheckBox stream = new CheckBox(this);
        stream.setText(getString(R.string.stream_label));
        stream.setTextColor(Ui.FG);
        stream.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17);
        stream.setMinHeight(Ui.dp(this, 48));
        stream.setChecked(prefs.getBoolean("accessibilityStream", true));
        stream.setOnCheckedChangeListener((v, on) -> {
            prefs.edit().putBoolean("accessibilityStream", on).apply();
            changed();
            NvidiatorService s = NvidiatorService.get();
            if (s != null) s.speak(getString(on ? R.string.stream_on : R.string.stream_off), true);
        });
        col.addView(stream);
        Ui.text(this, col, getString(R.string.stream_note));

        // TalkBack (our addition)
        col = section(getString(R.string.talkback_heading));
        Ui.text(this, col, NvidiatorService.hasSecureSettings(this)
                ? getString(R.string.talkback_switch_ready)
                : getString(R.string.talkback_switch_setup, getPackageName()));

        // Add-ons (our addition)
        col = section(getString(R.string.addons_heading));
        check(col, getString(R.string.settings_auto_updates), Prefs.AUTO_UPDATE_ADDONS, false);
        Ui.button(this, col, getString(R.string.permissions_title), v -> startActivity(new Intent(this, PermissionsActivity.class)));
        // Optional: the NVDA folder in the file manager needs All files access. Offered here,
        // never asked for at start.
        if (android.os.Build.VERSION.SDK_INT >= 30) {
            boolean filesOk = android.os.Environment.isExternalStorageManager();
            Ui.button(this, col, getString(filesOk ? R.string.files_access_on : R.string.files_access_off), v -> {
                try {
                    startActivity(new Intent(android.provider.Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                            android.net.Uri.parse("package:" + getPackageName())));
                } catch (Throwable t) {
                    try { startActivity(new Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                            android.net.Uri.parse("package:" + getPackageName()))); } catch (Throwable ignored) { }
                }
            });
        }

        // Gaming mode (our addition): NVDA goes quiet in the apps marked as games, and
        // speaks again while an edit box is focused there.
        col = section(getString(R.string.gaming_heading));
        check(col, getString(R.string.gaming_mode_label), Prefs.GAMING_MODE, false);
        Ui.text(this, col, getString(R.string.gaming_note));
        Ui.button(this, col, getString(R.string.game_add), v -> showGamePicker());
        java.util.Set<String> gameList = Prefs.games(this);
        for (String gp : gameList) {
            String label = gp;
            try {
                label = getPackageManager().getApplicationInfo(gp, 0).loadLabel(getPackageManager()).toString()
                        + " (" + gp + ")";
            } catch (Exception ignored) {
            }
            Ui.button(this, col, getString(R.string.game_remove_row, label), v -> {
                java.util.Set<String> left = Prefs.games(this);
                left.remove(gp);
                prefs.edit().putStringSet(Prefs.GAMES, left).apply();
                changed();
                recreate();
            });
        }

        // Advanced (real effects: explore-by-touch gate, audio ducking, sound volume) and
        // Mouse (real effects: pointer follow, Android pointer speed) — the same prefs the
        // wx panels read, so both screens stay in step.
        col = section(t("advancedHeading"));
        check(col, t("exploreTouch"), "exploreByTouch", true);
        Ui.text(this, col, t("exploreTouchNote"));
        check(col, t("audioDucking"), "audioDucking", true);
        check(col, getString(R.string.set_sound_follows), Prefs.SOUND_VOLUME_FOLLOWS, false);
        Ui.text(this, col, t("audioDuckingNote"));
        Ui.button(this, col, t("soundVolumeLabel"), v -> showSoundVolume());

        col = section(t("mouseHeading"));
        check(col, t("mouseFollowLabel"), "mouseFollow", false);
        Ui.text(this, col, t("mouseFollowNote"));
        Ui.button(this, col, t("mouseSpeedLabel"), v -> showMouseSpeed());

        // Add-on settings: like NVDA's own Settings dialog, every add-on settings category is a
        // category in this one list. Nothing here waits on Python on the screen thread.
        try {
            JSONArray panels = new JSONArray(panelsJson);
            for (int i = 0; i < panels.length(); i++) {
                JSONObject p = panels.optJSONObject(i);
                if (p == null) continue;
                final int panelId = p.optInt("id", i);
                final String title = p.optString("title", getString(R.string.addon_word));
                Ui.button(this, cats, title, v -> openAddonPanel(panelId, title));
                // A device test asks for one panel by name and gets that screen without tapping
                // through the categories. Nothing in the app sets this extra.
                String wanted = getIntent().getStringExtra(EXTRA_PANEL);
                if (wanted != null && wanted.equalsIgnoreCase(title)) openAddonPanel(panelId, title);
            }
        } catch (Throwable ignored) { }

        Ui.button(this, root, t("close"), v -> finish());
    }

    private volatile boolean openingPanel = false;
    private final java.util.Set<String> retryOnce = new java.util.HashSet<>();

    private void say(String msg) {
        android.widget.Toast.makeText(this, msg, android.widget.Toast.LENGTH_LONG).show();
        NvidiatorService s = NvidiatorService.get();
        if (s != null) s.speak(msg, true);
    }

    /** Opens one add-on's settings, with guards: one at a time, a time limit, and a panel
     *  that failed or froze is skipped with a short message instead of freezing the screen. */
    private void openAddonPanel(final int panelId, final String title) {
        java.util.Set<String> skipped = prefs.getStringSet("panelsSkipped", new java.util.HashSet<>());
        if (skipped.contains(title) && !retryOnce.contains(title)) {
            retryOnce.add(title);
            say(getString(R.string.panel_skipped, title));
            return;
        }
        if (openingPanel) return; // a second tap while one is opening does nothing
        CrashLog.note("opening add-on settings panel: " + title);
        openingPanel = true;
        prefs.edit().putString("panelOpening", title).commit();
        new Thread(() -> {
            String result = guarded(() -> NvdaPy.showAddonSettingsPanel(panelId), 10000, null);
            boolean opened = result != null && result.contains("\"ok\": true");
            java.util.Set<String> sk = new java.util.HashSet<>(prefs.getStringSet("panelsSkipped", new java.util.HashSet<>()));
            if (opened) sk.remove(title); else sk.add(title);
            prefs.edit().putString("panelOpening", "").putStringSet("panelsSkipped", sk).commit();
            openingPanel = false;
            if (!opened) runOnUiThread(() -> say(getString(result == null ? R.string.panel_too_slow : R.string.panel_failed, title)));
        }, "addon-settings").start();
    }

    /** Advanced sound volume: pick a percent, it applies at once (Sounds volume). */
    private void showSoundVolume() {
        final String[] items = new String[]{"0", "25", "50", "75", "100"};
        new android.app.AlertDialog.Builder(this)
                .setTitle(getString(R.string.soundVolumeLabel))
                .setItems(items, (d, which) -> {
                    int v = Integer.parseInt(items[which]);
                    prefs.edit().putInt("soundVolume", v).apply();
                    Sounds.setVolume(v);
                    NvdaPy.prefChanged("soundVolume", String.valueOf(v));
                    android.widget.Toast.makeText(this, getString(R.string.soundVolumeLabel) + " " + items[which],
                            android.widget.Toast.LENGTH_SHORT).show();
                })
                .setNegativeButton(getString(R.string.wx_cancel), null)
                .show();
    }

    /** Mouse pointer speed: 1-20, mapped onto Android's -7..7 pointer speed. */
    private void showMouseSpeed() {
        final String[] items = new String[]{"1", "4", "7", "11", "14", "17", "20"};
        new android.app.AlertDialog.Builder(this)
                .setTitle(getString(R.string.mouseSpeedLabel))
                .setItems(items, (d, which) -> {
                    int v = Integer.parseInt(items[which]);
                    prefs.edit().putInt("mouseSpeed", v).apply();
                    NvidiatorService s = NvidiatorService.get();
                    if (s != null) s.applyPointerSpeed(v);
                    NvdaPy.prefChanged("mouseSpeed", String.valueOf(v));
                    android.widget.Toast.makeText(this, getString(R.string.mouseSpeedLabel) + " " + items[which],
                            android.widget.Toast.LENGTH_SHORT).show();
                })
                .setNegativeButton(getString(R.string.wx_cancel), null)
                .show();
    }

    /** The gaming-mode app picker: every launchable app, so the user can mark any app
     *  they want as a game, not only the one on screen. */
    private void showGamePicker() {
        try {
            Intent main = new Intent(Intent.ACTION_MAIN, null);
            main.addCategory(Intent.CATEGORY_LAUNCHER);
            java.util.List<android.content.pm.ResolveInfo> apps =
                    getPackageManager().queryIntentActivities(main, 0);
            java.util.Map<String, String> byPkg = new java.util.LinkedHashMap<>();
            for (android.content.pm.ResolveInfo ri : apps) {
                String pkg = ri.activityInfo != null ? ri.activityInfo.packageName : null;
                if (pkg == null || getPackageName().equals(pkg) || byPkg.containsKey(pkg)) continue;
                CharSequence lbl = ri.loadLabel(getPackageManager());
                byPkg.put(pkg, (lbl == null || lbl.length() == 0) ? pkg : lbl.toString());
            }
            if (byPkg.isEmpty()) return;
            String[] items = byPkg.values().toArray(new String[0]);
            final String[] pkgs = byPkg.keySet().toArray(new String[0]);
            new android.app.AlertDialog.Builder(this)
                    .setTitle(getString(R.string.game_pick_title))
                    .setItems(items, (d, which) -> {
                        if (which < 0 || which >= pkgs.length) return;
                        java.util.Set<String> g = Prefs.games(this);
                        g.add(pkgs[which]);
                        prefs.edit().putStringSet(Prefs.GAMES, g).apply();
                        NvdaPy.gameSettingsChanged();
                        android.widget.Toast.makeText(this,
                                getString(R.string.game_added_settings) + " " + items[which],
                                android.widget.Toast.LENGTH_SHORT).show();
                        recreate();
                    })
                    .setNegativeButton(getString(R.string.wx_cancel), null)
                    .show();
        } catch (Throwable t) {
            Log.w("Settings", "game picker", t);
        }
    }

    private LinearLayout root, cats, openSection;
    private final List<LinearLayout> sections = new ArrayList<>();

    private LinearLayout section(String title) {
        LinearLayout sec = new LinearLayout(this);
        sec.setOrientation(LinearLayout.VERTICAL);
        sec.setVisibility(View.GONE);
        Ui.heading(this, sec, title, 20);
        root.addView(sec);
        sections.add(sec);
        Ui.button(this, cats, title, v -> showSection(sec));
        return sec;
    }

    private void showSection(LinearLayout sec) {
        cats.setVisibility(View.GONE);
        for (LinearLayout x : sections) x.setVisibility(x == sec ? View.VISIBLE : View.GONE);
        openSection = sec;
        View h = sec.getChildAt(0);
        h.post(() -> h.sendAccessibilityEvent(android.view.accessibility.AccessibilityEvent.TYPE_VIEW_FOCUSED));
        h.post(() -> h.performAccessibilityAction(android.view.accessibility.AccessibilityNodeInfo.ACTION_ACCESSIBILITY_FOCUS, null));
    }

    @Override
    public void onBackPressed() {
        if (openSection != null) {
            openSection.setVisibility(View.GONE);
            cats.setVisibility(View.VISIBLE);
            int i = sections.indexOf(openSection);
            openSection = null;
            View c = i >= 0 && i < cats.getChildCount() ? cats.getChildAt(i) : null;
            if (c != null) c.post(() -> c.performAccessibilityAction(android.view.accessibility.AccessibilityNodeInfo.ACTION_ACCESSIBILITY_FOCUS, null));
            return;
        }
        super.onBackPressed();
    }

    private void buildSynthChooser(LinearLayout col) {
        final TextView label = Ui.text(this, col, t("synthesizer"));
        final Spinner sp = new Spinner(this);
        sp.setContentDescription(t("synthesizer"));
        col.addView(sp);
        probe = new TextToSpeech(this, status -> runOnUiThread(() -> {
            if (isFinishing()) return;
            List<TextToSpeech.EngineInfo> engines = probe.getEngines();
            // "" | an Android engine package | "addon:<name>", as in NVDA's Preferences >
            // Speech > Choose synthesizer: add-on synthesizers are listed too.
            final List<String> pkgs = new ArrayList<>();
            List<String> labels = new ArrayList<>();
            pkgs.add("");
            labels.add(getString(R.string.phone_default_engine));
            for (TextToSpeech.EngineInfo e : engines) {
                pkgs.add(e.name);
                labels.add(e.label);
            }
            try {
                JSONArray syns = new JSONArray(synthJson);
                for (int i = 0; i < syns.length(); i++) {
                    JSONObject sObj = syns.getJSONObject(i);
                    String nm = sObj.optString("name");
                    pkgs.add("addon:" + nm);
                    labels.add(sObj.optString("description", nm) + " (" + getString(R.string.addon_word) + ")");
                }
            } catch (Exception ignored) {
            }
            // Same rule as the language: a synthesizer list that failed or came back empty shows
            // what is saved instead of falling back to row 0, which the callback would then save.
            String savedSynth = prefs.getString(Prefs.SYNTH, "");
            String savedSynthValue = savedSynth.isEmpty()
                    ? prefs.getString(Prefs.ENGINE, "") : "addon:" + savedSynth;
            String savedSynthLabel = savedSynth.isEmpty()
                    ? (savedSynthValue.isEmpty() ? getString(R.string.phone_default_engine) : savedSynthValue)
                    : savedSynth + " (" + getString(R.string.addon_word) + ")";
            int cur = SpinnerChoice.indexOfOrAdd(pkgs, labels, savedSynthValue, savedSynthLabel);
            bindSpinner(sp, labels, cur, i -> {
                String val = pkgs.get(i);
                if (val.startsWith("addon:")) {
                    String name = val.substring(6);
                    if (!SpinnerChoice.isChange(name, prefs.getString(Prefs.SYNTH, ""))) return;
                    prefs.edit().putString(Prefs.SYNTH, name).putString("voice", "").apply();
                    // Select synthesizer FIRST on background thread, then refresh voices without clobbering synthActive.
                    new Thread(() -> {
                        NvdaPy.selectSynth(name);
                        runOnUiThread(() -> {
                            populateVoiceSpinner();
                            changed();
                        });
                    }).start();
                    return;
                }
                boolean wasAddon = !prefs.getString(Prefs.SYNTH, "").isEmpty();
                prefs.edit().putString(Prefs.SYNTH, "").apply();
                if (!wasAddon && !SpinnerChoice.isChange(val, prefs.getString(Prefs.ENGINE, ""))) return;
                if (!val.equals(prefs.getString(Prefs.ENGINE, ""))) {
                    prefs.edit().putString(Prefs.ENGINE, val).apply();
                }
                prefs.edit().putString("voice", "").apply();
                new Thread(() -> {
                    NvdaPy.selectSynth("");
                    runOnUiThread(() -> {
                        NvidiatorService s = NvidiatorService.get();
                        if (s != null) s.restartSpeech();
                        populateVoiceSpinner();
                    });
                }).start();
            });
            probe.shutdown();
        }));
    }


    private void buildVoiceChooser(LinearLayout col) {
        TextView l = Ui.text(this, col, getString(R.string.settings_voice));
        l.setTextColor(Ui.FG);
        l.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        voiceSpinner = new Spinner(this);
        voiceSpinner.setContentDescription(getString(R.string.settings_voice));
        col.addView(voiceSpinner);
        populateVoiceSpinner();
    }

    private void populateVoiceSpinner() {
        if (voiceSpinner == null || isFinishing()) return;
        final String savedSynth = prefs.getString(Prefs.SYNTH, "");
        final String savedVoice = prefs.getString("voice", "");
        if ("espeak".equals(savedSynth)) {
            new Thread(() -> {
                String vJson = NvdaPy.synthVoices();
                runOnUiThread(() -> {
                    if (isFinishing() || voiceSpinner == null) return;
                    final List<String> ids = new ArrayList<>();
                    final List<String> labels = new ArrayList<>();
                    ids.add("");
                    labels.add("Default");
                    try {
                        JSONArray arr = new JSONArray(vJson);
                        for (int i = 0; i < arr.length(); i++) {
                            JSONObject o = arr.getJSONObject(i);
                            String id = o.optString("id", "");
                            String nm = o.optString("name", id);
                            if (!id.isEmpty()) { ids.add(id); labels.add(nm); }
                        }
                    } catch (Exception ignored) { }
                    int cur = SpinnerChoice.indexOfOrAdd(ids, labels, savedVoice,
                            savedVoice.isEmpty() ? "Default" : savedVoice);
                    bindSpinner(voiceSpinner, labels, cur, i -> {
                        String v = ids.get(i);
                        if (!SpinnerChoice.isChange(v, prefs.getString("voice", ""))) return;
                        prefs.edit().putString("voice", v).apply();
                        changed();
                    });
                });
            }).start();
            return;
        }
        // Android TTS / OneCore / SAPI5: enumerate voices from the selected Android TTS engine.
        String eng = prefs.getString(Prefs.ENGINE, "");
        final TextToSpeech[] holder = new TextToSpeech[1];
        TextToSpeech.OnInitListener initL = status -> runOnUiThread(() -> {
            if (isFinishing() || voiceSpinner == null) {
                if (holder[0] != null) try { holder[0].shutdown(); } catch (Throwable ignored) {}
                return;
            }
            final List<String> ids = new ArrayList<>();
            final List<String> labels = new ArrayList<>();
            ids.add("");
            labels.add("Default");
            try {
                if (status == TextToSpeech.SUCCESS && holder[0] != null) {
                    java.util.Set<android.speech.tts.Voice> vs = holder[0].getVoices();
                    if (vs != null) {
                        List<android.speech.tts.Voice> sorted = new ArrayList<>(vs);
                        sorted.sort((a, b) -> {
                            String la = a.getLocale() != null ? a.getLocale().getDisplayName() : a.getName();
                            String lb = b.getLocale() != null ? b.getLocale().getDisplayName() : b.getName();
                            int c = la.compareToIgnoreCase(lb);
                            return c != 0 ? c : a.getName().compareToIgnoreCase(b.getName());
                        });
                        for (android.speech.tts.Voice v : sorted) {
                            if (v.isNetworkConnectionRequired()) continue;
                            String loc = v.getLocale() != null ? v.getLocale().getDisplayName() : "";
                            ids.add(v.getName());
                            labels.add(loc.isEmpty() ? v.getName() : (loc + " — " + v.getName()));
                            if (ids.size() > 80) break;
                        }
                    }
                }
            } catch (Throwable ignored) { }
            if (holder[0] != null) try { holder[0].shutdown(); } catch (Throwable ignored) {}
            int cur = SpinnerChoice.indexOfOrAdd(ids, labels, savedVoice,
                    savedVoice.isEmpty() ? "Default" : savedVoice);
            bindSpinner(voiceSpinner, labels, cur, i -> {
                String v = ids.get(i);
                if (!SpinnerChoice.isChange(v, prefs.getString("voice", ""))) return;
                prefs.edit().putString("voice", v).apply();
                changed();
            });
        });
        holder[0] = eng.isEmpty() ? new TextToSpeech(this, initL) : new TextToSpeech(this, initL, eng);
    }

    interface Pick { void picked(int index); }

    private void spinner(LinearLayout col, String label, List<String> items, int selected, Pick pick) {
        TextView l = Ui.text(this, col, label);
        l.setTextColor(Ui.FG);
        l.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        Spinner sp = new Spinner(this);
        sp.setContentDescription(label.replaceAll(":\\s*$", ""));
        col.addView(sp);
        bindSpinner(sp, items, Math.max(0, selected), pick);
    }

    private void bindSpinner(Spinner sp, List<String> items, int selected, Pick pick) {
        ArrayAdapter<String> ad = new ArrayAdapter<String>(this, android.R.layout.simple_spinner_item, items) {
            @Override
            public View getView(int position, View convertView, android.view.ViewGroup parent) {
                View v = super.getView(position, convertView, parent);
                if (v instanceof TextView) {
                    ((TextView) v).setTextColor(Ui.FG);
                    ((TextView) v).setTextSize(TypedValue.COMPLEX_UNIT_SP, 18);
                }
                return v;
            }
        };
        ad.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        sp.setAdapter(ad);
        sp.setSelection(selected, false);
        sp.setMinimumHeight(Ui.dp(this, 48));
        sp.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> p, View v, int pos, long id) { pick.picked(pos); }
            @Override public void onNothingSelected(AdapterView<?> p) {}
        });
    }

    private void check(LinearLayout col, String label, String key, boolean def) {
        CheckBox cb = new CheckBox(this);
        cb.setText(label);
        cb.setTextColor(Ui.FG);
        cb.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17);
        cb.setMinHeight(Ui.dp(this, 48));
        boolean on = prefs.getBoolean(key, def);
        cb.setChecked(on);
        // The check box's own state is what says "checked": the platform and the reader both speak
        // it. Writing the state into the description as well made every setting say it twice -
        // "Play sounds, checked, check box, checked" - so the description is the label alone.
        cb.setContentDescription(label);
        cb.setOnCheckedChangeListener((v, checked) -> {
            prefs.edit().putBoolean(key, checked).apply();
            changed();
            NvidiatorService s = NvidiatorService.get();
            if (s != null) s.applyPref(key, String.valueOf(checked));
        });
        col.addView(cb);
    }

    private void slider(LinearLayout col, String label, String key, int def) {
        final TextView l = Ui.text(this, col, label + ": " + prefs.getInt(key, def));
        l.setTextColor(Ui.FG);
        l.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        SeekBar sb = new SeekBar(this);
        sb.setMax(100);
        sb.setProgress(prefs.getInt(key, def));
        sb.setContentDescription(label);
        sb.setKeyProgressIncrement(5);
        sb.setMinimumHeight(Ui.dp(this, 48));
        sb.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar s, int v, boolean fromUser) {
                l.setText(label + ": " + v);
                prefs.edit().putInt(key, v).apply();
                changed();
            }
            @Override public void onStartTrackingTouch(SeekBar s) {}
            @Override public void onStopTrackingTouch(SeekBar s) {}
        });
        col.addView(sb, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, Ui.dp(this, 48)));
    }

    @Override
    protected void onDestroy() {
        try { if (probe != null) probe.shutdown(); } catch (Exception ignored) {}
        super.onDestroy();
    }

    // ---- 2.6: the user's own speech dictionary ----------------------------------------------

    private void dictAdd() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        final android.widget.EditText from = new android.widget.EditText(this);
        from.setHint(R.string.dict_word_hint);
        from.setContentDescription(getString(R.string.dict_word_hint));
        final android.widget.EditText to = new android.widget.EditText(this);
        to.setHint(R.string.dict_replacement_hint);
        to.setContentDescription(getString(R.string.dict_replacement_hint));
        final CheckBox whole = new CheckBox(this);
        whole.setText(R.string.dict_whole_words);
        box.addView(from); box.addView(to); box.addView(whole);
        new android.app.AlertDialog.Builder(this).setTitle(R.string.dict_add_title).setView(box)
                .setPositiveButton(getString(R.string.dialog_add), (d, w) -> new Thread(() -> {
                    String msg;
                    try {
                        NvdaPy.ensure(this);
                        String r = NvdaPy.userDictionary("add", from.getText().toString(), to.getText().toString(), whole.isChecked());
                        String err = new org.json.JSONObject(r).optString("error");
                        msg = err.isEmpty() ? getString(R.string.dict_added) : err;
                    } catch (Throwable t) { msg = getString(R.string.dict_add_failed); }
                    final String m = msg;
                    runOnUiThread(() -> Ui.speak(m));
                }).start())
                .setNegativeButton(getString(R.string.dialog_cancel), null).show();
    }

    private void dictList() {
        new Thread(() -> {
            final List<String> rows = new ArrayList<>();
            try {
                NvdaPy.ensure(this);
                org.json.JSONArray a = new org.json.JSONArray(NvdaPy.userDictionary("list", "", "", false));
                for (int i = 0; i < a.length(); i++) {
                    org.json.JSONObject o = a.getJSONObject(i);
                    rows.add(getString(R.string.dict_row_fmt, o.optString("pattern"), o.optString("replacement")));
                }
            } catch (Throwable ignored) { }
            runOnUiThread(() -> {
                if (rows.isEmpty()) { Ui.speak(getString(R.string.dict_empty)); return; }
                new android.app.AlertDialog.Builder(this).setTitle(R.string.dict_remove_title)
                        .setItems(rows.toArray(new String[0]), (d, which) -> new Thread(() -> {
                            try { NvdaPy.userDictionary("remove", String.valueOf(which), "", false); } catch (Throwable ignored) { }
                            runOnUiThread(() -> Ui.speak(getString(R.string.dict_removed)));
                        }).start())
                        .setNegativeButton(getString(R.string.dialog_close), null).show();
            });
        }).start();
    }
}
