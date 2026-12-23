<img src="icon-512.png" alt="" width="96" align="right">

# Nvidiator Android

**An unofficial port of NVDA's sound and soul to Android. This build is a fork of the original
author's Nvidiator, kept in step with him and carrying fixes of its own.**

<!-- ORIGINAL AUTHOR: the name below is the only place it appears. His GitHub profile carries no
     display name, so the handle is the name: it is what his commits and his profile show, and it
     is linked so it cannot be mistaken for a made-up name. If he sets a display name, replace the
     link text with it and nothing else in this file needs to change. -->
**Nvidiator is the work of [muttakimmemon-hash](https://github.com/muttakimmemon-hash)**, who built
the screen reader, the NVDA compatibility layer and everything below that makes it sound like NVDA.
This repository is a fork of his work, and the credit is his.

> **Unofficial.** Nvidiator is not made, endorsed or supported by NV Access, and it is not NVDA for
> Android. It is a hobby project that takes NVDA's own Python modules, sounds, wording and
> translations and runs them inside an Android screen reader. There can be rough edges, and
> different phones behave differently.

## What this build is

This is the fork's build, not the original author's. It differs from his in these ways, and the
list is kept current:

- **It installs as its own app.** The package is `com.irondonkey.nvidiator.sidebyside`; his is
  `com.irondonkey.nvidiator`. Both can be installed at the same time.
- **One menu.** His 7.4 drew the full menu as its own screen and a shorter, different menu over
  other apps when the first did not open. This build draws the one menu over any other app and
  shows it as its own screen inside Nvidiator, which is the shape his own 7.5 took.
- **Roles and states are spoken with NVDA's translated labels** instead of the enum member's name,
  so a checkbox is announced as "checkbox" in the phone's language rather than as `checkbox` in
  every language.
- **A speech engine that dies is recovered and reported.** Speech counts the failures, restarts the
  engine, and says so using eSpeak when it does not come back, instead of going silent.
- **Nothing in the NVDA folder installs itself.** An add-on dropped in `/sdcard/NVDA/addons` opens
  the same confirmation the "open with" route uses.
- **Add-on scripts run off the UI thread**, so a script that loops cannot freeze the reader.
- **Gestures the phone cannot send are not offered.** Two of the three default menu gestures only
  exist from Android 11; below that the app neither offers them nor counts them as ways into the
  menu.
- **Keyboard commands are rebindable**, in the same screen as touch gestures, with the same
  conflict rules and the same per-command reset.
- **The build is reproducible from a clean clone.** eSpeak NG is built from source in CI rather than
  committed as binaries, and the APK is checked for its voice data before it is made.

What is not verified: none of this has been run on a phone by this fork's author. The tests and CI
verify the build, not the behaviour on a device. Treat a build from here as a candidate.

## What Nvidiator does

This is the original author's description, kept as he wrote it.

Nvidiator is an Android accessibility service (a screen reader, like TalkBack) written in Java. The
parts that make NVDA sound like NVDA run as real NVDA Python code on the phone, through
[Chaquopy](https://chaquo.com/chaquopy/):

- **NVDA's sounds and beeps**: the start and exit sounds, errors, browse and focus mode, the
  progress-bar and input-help tones.
- **NVDA's wording**: roles, states and messages come from NVDA's own `controlTypes` and
  `characterProcessing`, in NVDA's own translations (73 languages, compiled from NVDA's `nvda.po`
  files). Punctuation and symbol levels use NVDA's `symbols.dic`, and spelling uses NVDA's character
  descriptions.
- **NVDA's menus and screens**: the NVDA menu, the Exit dialog, the welcome dialog, Settings (in
  NVDA's categories), Input gestures, the Add-on Store, the Speech viewer and the Python console use
  NVDA's exact text, translated by NVDA's translators. The only additions are a short gesture or key
  hint under menu items, notes where a setting works differently on Android, a tutorial and a quick
  reference.
- **NVDA's Python console**: NVDA's own console code, running on the phone.
- **NVDA add-ons**: many NVDA add-ons load, with a compatibility layer for the NVDA and Windows
  modules they import, and you can browse and install from NV Access's online Add-on Store list.
- **NVDA's commands**: touch gestures follow NVDA's touch-screen commands, and a Bluetooth or USB
  keyboard gets NVDA's keyboard commands with Insert or Caps Lock as the NVDA key, plus single
  letter navigation.

Speech comes from any Android text-to-speech engine you have installed (the phone's default, or one
you choose in Settings).

## Installing beside the original Nvidiator

This build installs as `com.irondonkey.nvidiator.sidebyside`, so it can sit on the same phone as the
original author's build, which uses `com.irondonkey.nvidiator`.

**If you already have the earlier 0.2.1 pre-release installed, uninstall it first.** That build used
`com.irondonkey.nvidiator`, and Android treats a different package name as a different app: this
build will not install over it, and the old one keeps its data. Nothing carries across either way,
so your settings, add-ons, the NVDA folder and the extracted Python files start fresh here. The
reason for the rename is the other half of it: both builds can now be installed at once.

To give this build the permission for the one-step TalkBack switch, use its own package name, which
the app prints in Settings, Add-ons:

```
adb shell pm grant com.irondonkey.nvidiator.sidebyside android.permission.WRITE_SECURE_SETTINGS
```

## Building it

You need a JDK, the Android SDK with NDK r27c and cmake 3.22.1, and an Android NDK toolchain for the
eSpeak build.

1. Build eSpeak NG for the two ABIs. The libraries and voice data are not in the repo:

   ```
   ANDROID_NDK_HOME=$ANDROID_SDK_ROOT/ndk/27.2.12479018 sh tools/build_espeak_android.sh
   ```

   This writes `src/main/jniLibs/arm64-v8a/libespeak-ng.so`, `src/main/jniLibs/x86_64/libespeak-ng.so`
   and `src/main/assets/espeak-ng-data.zip`. Without them the APK builds but has no built-in voice,
   so CI passes `-PrequireEspeak` to make a missing piece a hard failure.

2. Build the APKs:

   ```
   ./gradlew assembleDebug          # debug-signed, one APK per ABI plus a universal one
   ./gradlew assembleRelease        # release-signed, needs NVDA_KEYSTORE_FILE and friends
   ```

3. Run the tests. The Java decision tests need only a JVM; the Python tests CI runs are the
   ones listed in `.github/workflows/android.yml`, because the rest of `tests/` needs fixture
   bundles from a build machine:

   ```
   sh tests/java/run.sh
   for t in test_addon_library test_addons test_bridge test_console test_displaystring \
            test_gestures test_health test_inbox_gate test_menu test_package_name \
            test_store test_v26_speech test_wx; do
     python3 "tests/$t.py" || exit 1
   done
   ```

CI does all of this on every push to `dev` and on every pull request, and uploads the APKs as an
artifact. Publishing is manual only, by `workflow_dispatch` with the publish box ticked, and every
release is a pre-release.

## Where the documentation is

- `docs/production-plan.md` is the record: what is planned, what is done, and what "done" means for
  each step.
- `docs/analysis.md` is the audit this fork started from.
- `docs/nvidiator-75-comparison.md` is the comparison with the original author's 7.5 source.
- `docs/fork-study.md` is the study of TalkBack and its forks.
- `AGENTS.md` is the house rules for anyone working in this repository.
- `LICENSING.md` is what the licences mean for redistribution.

## Licence

GPL version 3 or later, because every APK contains eSpeak NG (GPL v3 or later) alongside NVDA's
GPL v2-or-later code. See [LICENSING.md](LICENSING.md) for the details and for what that means for
redistribution.

## Changelog

### 0.2.1+build.2
- Installs as `com.irondonkey.nvidiator.sidebyside`, beside the original Nvidiator. The previous
  0.2.1 pre-release has to be uninstalled first; nothing carries across.
- One menu, drawn by the reader over any other app, and a menu gesture that exists on every phone
  it is offered on.
- Input gestures: commands grouped by what they do, reset for one command or all, conflicts named
  before they take effect, and keyboard commands rebindable with the same rules.
- The offline add-on library lists only bundles that are there (issue #1).
- Scan for problems is on the menu's Tools page and is a bindable command.

### 0.2.1
- The first published pre-release of this fork: roles and states spoken with NVDA's translated
  labels, a dead speech engine restarted and reported, the NVDA folder asking before installing,
  add-on scripts off the UI thread, eSpeak built in CI.

### 7.4 (the original author's build)
- Removed the spoken All files access prompt at startup. Nothing is spoken and no settings screen
  opens when the screen reader starts. All files access is now an optional button in Settings,
  Add-ons, needed only for the NVDA folder in the file manager.
- At startup, Nvidiator says "Welcome to Nvidiator", using NVDA's welcome wording.
- The interface says Nvidiator instead of NVDA: the Nvidiator menu, Exit Nvidiator, Nvidiator
  Settings, the welcome and exit dialogs, spoken messages and the translations. Internal modules,
  gestures (kb:NVDA+...) and the add-on compatibility layer are unchanged, so NVDA add-ons keep
  working.
- Fixed Weather Plus failing to load: the Windows message-sound constants it uses (such as
  MB_ICONEXCLAMATION) are now provided by winsound, and a sound that cannot play no longer stops an
  add-on.
- Help now has NVDA's What's new and Welcome dialog items.
- The in-app changelog is up to date again, and the permissions note and NVDA folder messages are in
  English.

### 7.3 (the original author's build)
- NVDA menu now matches NVDA on Windows. Preferences: Settings..., Speech dictionaries, Input
  gestures..., then add-on entries. Tools: View log, Speech viewer, Add-on store..., Python console,
  Reload plugins, then every entry add-ons put under Tools, with sub-menus kept as sub-menus. Help:
  NVDA's entries, then add-on entries.
- Add-on settings panels show only as categories in NVDA's Settings; the separate add-on lists
  (Tools add-ons, Add-on commands, Health scan) are gone from the NVDA menu.
- New Tools > View log (NVDA's log viewer). Reload plugins says "Plugins reloaded".
- Removed the Wine-based DLL synthesizer bridge (wineSynth, Wine DLL proxy) and the Windows Games
  Runner add-on, its file picker mode, Winlator setup screen and install-packages permission.
  Leftover files from them are deleted on first start.

### 5.0 (the original author's build)
- **Custom Actions Double-Tap Fixed**: NVDA now handles double-tap directly on Android 11+, so
  swiping up or down to pick an action (such as Uninstall, Reply, or Add to Home screen) and
  double-tapping executes that action instead of opening the app or item.
- **Classic Windows NVDA eSpeak & 44+ Voices**: Built-in eSpeak now defaults to the classic Windows
  NVDA Max (`en+max`) voice with real inflection, clean audio startup/teardown, and 44+ selectable
  voices and variants in Speech settings.
- **Smoother, Faster Scrolling Without Jumping to Window Title**: Scrolling stays inside the active
  list or page instead of snapping focus back to the window title, with faster swipe response.
- **Improved Direct Boot Mode**: Hardened pre-unlock startup and eSpeak initialization so Direct
  Boot speaks reliably before first unlock.
- **Resource Monitor, NVDA Battery Report & Day of the Week Fixed**: Resource Monitor reports
  Windows 11 23H2 (`22631.4529`) with no missing revision error, NVDA Battery Report's Generate
  button creates and parses a real HTML battery report from Android battery data, and Day of the
  Week passes the picked date cleanly so it always speaks the right weekday.
