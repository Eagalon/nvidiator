// Nvidiator Android: an unofficial Android port of NVDA's sound and feel.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.content.Context;
import android.content.SharedPreferences;

/** Settings, with NVDA's defaults where NVDA has one. */
public final class Prefs {
    public static final String FILE = "nvidiator";

    /** Whether the notice about an older Nvidiator on the phone has been shown. */
    public static final String OLD_APP_NOTICE = "oldAppNotice";
    public static final String ENGINE = "engine";            // TTS engine package, "" = phone default
    public static final String SYNTH = "synth";              // add-on synthesizer name, "" = Android speech
    public static final String LANGUAGE = "language";        // NVDA locale, "" = phone language
    public static final String RATE = "rate";                // 0-100, NVDA default 50
    public static final String PITCH = "pitch";              // 0-100, NVDA default 50
    public static final String VOLUME = "volume";            // 0-100, NVDA default 100
    public static final String SPEECH_MODE = "speechMode";   // talk, beeps, off
    public static final String SYMBOL_LEVEL = "symbolLevel"; // 0, 100, 200, 300; NVDA default 100 (some)
    public static final String SOUNDS = "sounds";
    public static final String MODE_SOUNDS = "modeSounds";
    public static final String TYPED_CHARS = "typedChars";
    public static final String TYPED_WORDS = "typedWords";
    public static final String REPORT_CONTAINERS = "reportContainers";
    public static final String REPORT_POSITION = "reportPosition";
    public static final String REPORT_DESCRIPTIONS = "reportDescriptions";
    public static final String PROGRESS_BEEPS = "progressBeeps";
    public static final String NOTIFICATIONS = "notifications";
    public static final String QUICK_NAV = "quickNav";
    public static final String ROTOR = "rotor";                        // the rotor dial: "" is off, otherwise a quick navigation kind
    public static final String KEY_INSERT = "keyInsert";
    public static final String KEY_CAPSLOCK = "keyCapsLock";
    public static final String LIFT_TO_TYPE = "liftToType";
    public static final String REPORT_DYNAMIC = "reportDynamic";
    // v0.2
    public static final String AUTO_SCROLL = "autoScroll";              // scroll lists at the end, Android only
    public static final String SPLIT_TAP = "splitTap";                  // read gestures from the fingers, which split tap needs
    public static final String TAP_INTERRUPT = "tapInterrupt";          // stop speech when a finger lands, and on double tap / double tap and hold
    public static final String SAY_CAP = "sayCap";                      // NVDA sayCapForCapitals, default off
    public static final String BEEP_CAPS = "beepCaps";                  // NVDA beepForCapitals, default off
    public static final String CAP_PITCH = "capPitch";                  // NVDA capPitchChange, default 30
    public static final String INTERRUPT_TYPED = "interruptTyped";      // NVDA speechInterruptForCharacters, default on
    public static final String DELAYED_DESCRIPTIONS = "delayedDescriptions"; // NVDA delayedCharacterDescriptions, default off
    public static final String SUGGESTION_SOUNDS = "suggestionSounds";  // NVDA reportAutoSuggestionsWithSound, default on
    public static final String SOUND_VOLUME_FOLLOWS = "soundVolumeFollows"; // NVDA soundVolumeFollowsVoice, default off
    public static final String SOUND_VOLUME = "soundVolume";            // NVDA soundVolume, default 100
    public static final String CLIPBOARD_SOUNDS = "clipboardSounds";    // NVDA Remote clipboard sounds for copy and paste
    public static final String CONNECTION_SOUNDS = "connectionSounds";  // NVDA Remote connected/disconnected sounds for internet
    public static final String SPEAK_COMMAND_KEYS = "speakCommandKeys"; // NVDA speakCommandKeys, default off
    public static final String LOCK_ANNOUNCE = "lockAnnounce";          // announce screen locked / unlocked
    public static final String POWER_ANNOUNCE = "powerAnnounce";        // announce charger connected / disconnected
    public static final String SHOW_WELCOME = "showWelcomeDialogAtStartup"; // NVDA's welcome dialog checkbox
    public static final String WELCOME_DONE = "welcomeShown";
    public static final String RATE_BOOST = "rateBoost";                // NVDA rate boost, default off
    public static final String REPORT_TOOLTIPS = "reportTooltips";      // NVDA reportTooltips, default off
    public static final String REPORT_HEADINGS = "reportHeadings";      // document formatting: headings
    public static final String REPORT_LINKS = "reportLinks";            // document formatting: links
    public static final String GESTURE_MAP = "gestureMap";              // JSON of user gesture overrides
    public static final String KEY_MAP = "keyMap";                      // JSON of user keyboard overrides
    public static final String ADDON_WARNING = "addonStoreWarning";     // NVDA showWarning for add-on store
    public static final String AUTO_UPDATE_ADDONS = "autoUpdateAddons"; // add-on updates install themselves at start
    public static final String GAMING_MODE = "gamingMode";              // go quiet in the apps marked as games
    public static final String LAST_TALKBACK = "lastTalkBack";           // the TalkBack that was on before the switch
    public static final String GAMES = "gamesList";                     // package names of the user's games
    public static final String SLEEPING_APPS = "sleepingApps";           // package names the user put to sleep (NVDA sleep mode)
    public static final String BRAILLE_CONTRACTED = "brailleContracted"; // braille keyboard: contracted input, not computer braille
    /** The reader is meant to be on: set when the service connects, cleared whenever the app turns
     *  the reader off on purpose. ReaderGuard reads it to tell a deliberate off from the platform
     *  taking the service away. */
    public static final String READER_WANTED = "readerWanted";
    /** Whether to say so when the platform takes the reader away. On unless the person turns it off. */
    public static final String READER_GUARD = "readerGuard";

    private Prefs() {}

    /** Add-on updates install themselves only if the user asked for it. This used to default to
     *  on, which meant an update could install and run before the reader had said anything, in a
     *  process that holds an accessibility service, all files access and the clipboard. The
     *  bundles are hash-checked against the catalogue, so this was never a hole in the checking;
     *  it was the user never being asked. */
    public static boolean autoUpdateAddons(Context c) { return b(c, AUTO_UPDATE_ADDONS, false); }
    public static boolean gamingMode(Context c) { return b(c, GAMING_MODE, false); }
    /** True when the braille keyboard translates words with liblouis instead of typing computer
     *  braille, where a cell is the character it is. */
    public static boolean brailleContracted(Context c) { return b(c, BRAILLE_CONTRACTED, false); }

    /** The apps the user put to sleep, as a copy the caller may edit and save back. */
    public static java.util.Set<String> sleepingApps(Context c) {
        java.util.Set<String> s = get(c).getStringSet(SLEEPING_APPS, null);
        return new java.util.LinkedHashSet<>(s == null ? new java.util.LinkedHashSet<>() : s);
    }

    /** The apps marked as games, as a copy the caller may edit and save back. */
    public static java.util.Set<String> games(Context c) {
        java.util.Set<String> s = get(c).getStringSet(GAMES, null);
        return new java.util.LinkedHashSet<>(s == null ? new java.util.LinkedHashSet<>() : s);
    }


    private static volatile SharedPreferences memoryPrefs;

    /** During direct boot (before the first unlock) /data is still encrypted and the real
     *  preferences cannot be read; navigation in core mode still needs the settings, so an
     *  empty in-memory set answers until the real one opens. */
    private static SharedPreferences memoryPrefs() {
        if (memoryPrefs == null) memoryPrefs = new InMemoryPrefs();
        return memoryPrefs;
    }

    public static SharedPreferences get(Context c) {
        try {
            return c.getApplicationContext().getSharedPreferences(FILE, Context.MODE_PRIVATE);
        } catch (Throwable t) {
            return memoryPrefs();
        }
    }

    /** A tiny in-memory stand-in for SharedPreferences, only used before the first unlock. */
    private static final class InMemoryPrefs implements SharedPreferences {
        private final java.util.Map<String, Object> values = new java.util.HashMap<>();
        private final java.util.List<OnSharedPreferenceChangeListener> listeners = new java.util.ArrayList<>();

        public java.util.Map<String, ?> getAll() { return new java.util.HashMap<>(values); }
        public String getString(String k, String d) { Object v = values.get(k); return v instanceof String ? (String) v : d; }
        public java.util.Set<String> getStringSet(String k, java.util.Set<String> d) { Object v = values.get(k); return v instanceof java.util.Set ? (java.util.Set<String>) v : d; }
        public int getInt(String k, int d) { Object v = values.get(k); return v instanceof Integer ? (Integer) v : d; }
        public long getLong(String k, long d) { Object v = values.get(k); return v instanceof Long ? (Long) v : d; }
        public float getFloat(String k, float d) { Object v = values.get(k); return v instanceof Float ? (Float) v : d; }
        public boolean getBoolean(String k, boolean d) { Object v = values.get(k); return v instanceof Boolean ? (Boolean) v : d; }
        public boolean contains(String k) { return values.containsKey(k); }
        public void registerOnSharedPreferenceChangeListener(OnSharedPreferenceChangeListener l) { listeners.add(l); }
        public void unregisterOnSharedPreferenceChangeListener(OnSharedPreferenceChangeListener l) { listeners.remove(l); }
        public Editor edit() { return new Editor() {
            public Editor putString(String k, String v) { values.put(k, v); return this; }
            public Editor putStringSet(String k, java.util.Set<String> v) { values.put(k, v); return this; }
            public Editor putInt(String k, int v) { values.put(k, v); return this; }
            public Editor putLong(String k, long v) { values.put(k, v); return this; }
            public Editor putFloat(String k, float v) { values.put(k, v); return this; }
            public Editor putBoolean(String k, boolean v) { values.put(k, v); return this; }
            public Editor remove(String k) { values.remove(k); return this; }
            public Editor clear() { values.clear(); return this; }
            public boolean commit() { return true; }
            public void apply() { }
        }; }
    }

    public static int i(Context c, String key, int def) { return get(c).getInt(key, def); }
    public static boolean b(Context c, String key, boolean def) { return get(c).getBoolean(key, def); }
    public static String s(Context c, String key, String def) { return get(c).getString(key, def); }

    public static int rate(Context c) { return i(c, RATE, 50); }
    public static int pitch(Context c) { return i(c, PITCH, 50); }
    public static int volume(Context c) { return i(c, VOLUME, 100); }
    public static String speechMode(Context c) { return s(c, SPEECH_MODE, "talk"); }
    public static int symbolLevel(Context c) { return i(c, SYMBOL_LEVEL, 100); }
    /** Speak the main screen with Android's own voice while the reader is off (on by default). */
    public static final String SPEAK_BEFORE_READER = "speakBeforeReader";
    public static boolean speakBeforeReader(Context c) { return b(c, SPEAK_BEFORE_READER, true); }

    public static boolean sounds(Context c) { return b(c, SOUNDS, true); }
    public static boolean modeSounds(Context c) { return b(c, MODE_SOUNDS, true); }
    public static boolean typedChars(Context c) { return b(c, TYPED_CHARS, true); }
    public static boolean typedWords(Context c) { return b(c, TYPED_WORDS, false); }
    public static boolean reportContainers(Context c) { return b(c, REPORT_CONTAINERS, true); }
    public static boolean reportPosition(Context c) { return b(c, REPORT_POSITION, true); }
    public static boolean reportDescriptions(Context c) { return b(c, REPORT_DESCRIPTIONS, true); }
    public static boolean progressBeeps(Context c) { return b(c, PROGRESS_BEEPS, true); }
    public static boolean notifications(Context c) { return b(c, NOTIFICATIONS, false); }
    public static boolean quickNav(Context c) { return b(c, QUICK_NAV, true); }
    public static String rotor(Context c) { return s(c, ROTOR, Rotor.OFF); }
    public static boolean keyInsert(Context c) { return b(c, KEY_INSERT, true); }
    public static boolean keyCapsLock(Context c) { return b(c, KEY_CAPSLOCK, true); }
    public static boolean liftToType(Context c) { return b(c, LIFT_TO_TYPE, true); }
    public static boolean reportDynamic(Context c) { return b(c, REPORT_DYNAMIC, true); }
    public static boolean autoScroll(Context c) { return b(c, AUTO_SCROLL, true); }
    /** Off in build 9, and the switch is the point: the finger path is gated on this setting, on
     *  shutdown and on another reader, but not on game-quiet or sleep mode, so a single-finger tap
     *  in an app Nvidiator has stepped back from may not reach the app. A person who cannot
     *  navigate cannot reach the setting to turn it off again, so it is something they choose to
     *  try rather than something done to them. Turning the default on is a decision for a release
     *  once it has been on a few phones. */
    public static boolean splitTap(Context c) { return b(c, SPLIT_TAP, false); }
    public static boolean tapInterrupt(Context c) { return b(c, TAP_INTERRUPT, true); }
    public static boolean sayCap(Context c) { return b(c, SAY_CAP, false); }
    public static boolean beepCaps(Context c) { return b(c, BEEP_CAPS, false); }
    public static int capPitch(Context c) { return i(c, CAP_PITCH, 30); }
    public static boolean interruptTyped(Context c) { return b(c, INTERRUPT_TYPED, true); }
    public static boolean delayedDescriptions(Context c) { return b(c, DELAYED_DESCRIPTIONS, false); }
    public static boolean suggestionSounds(Context c) { return b(c, SUGGESTION_SOUNDS, true); }
    public static boolean soundVolumeFollows(Context c) { return b(c, SOUND_VOLUME_FOLLOWS, false); }
    public static int soundVolume(Context c) { return i(c, SOUND_VOLUME, 100); }
    public static boolean clipboardSounds(Context c) { return b(c, CLIPBOARD_SOUNDS, true); }
    public static boolean connectionSounds(Context c) { return b(c, CONNECTION_SOUNDS, false); }
    public static boolean speakCommandKeys(Context c) { return b(c, SPEAK_COMMAND_KEYS, false); }
    public static boolean lockAnnounce(Context c) { return b(c, LOCK_ANNOUNCE, true); }
    public static boolean powerAnnounce(Context c) { return b(c, POWER_ANNOUNCE, true); }
    public static boolean showWelcome(Context c) { return b(c, SHOW_WELCOME, false); } // v0.2: first run only, unless ticked
    public static boolean rateBoost(Context c) { return b(c, RATE_BOOST, false); }
    public static boolean reportHeadings(Context c) { return b(c, REPORT_HEADINGS, true); }
    public static boolean reportLinks(Context c) { return b(c, REPORT_LINKS, true); }
    public static boolean reportTooltips(Context c) { return b(c, REPORT_TOOLTIPS, true); }
    public static void put(Context c, String key, boolean v) { get(c).edit().putBoolean(key, v).apply(); }
    public static void put(Context c, String key, int v) { get(c).edit().putInt(key, v).apply(); }
    public static void put(Context c, String key, String v) { get(c).edit().putString(key, v).apply(); }
}
