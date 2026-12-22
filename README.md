<img src="icon-512.png" alt="" width="96" align="right">

# Nvidiator Android

**An unofficial port of NVDA's sound and soul to Android. Kind of stable, and fine for daily use.**

> **Unofficial.** Nvidiator is not made, endorsed or supported by NV Access, and it is not NVDA for Android. It is a hobby project that takes NVDA's own Python modules, sounds, wording and translations and runs them inside an Android screen reader. It is kind of stable and ready for daily use, but there can be rough edges. It works on the author's phone, but different phones may give different results. Read [Getting back to TalkBack](#getting-back-to-talkback) before you turn it on.

Nvidiator is an Android accessibility service (a screen reader, like TalkBack) written in Java. The parts that make NVDA sound like NVDA run as real NVDA Python code on the phone, through [Chaquopy](https://chaquo.com/chaquopy/):

- **NVDA's sounds and beeps**: the start and exit sounds, errors, browse and focus mode, the progress-bar and input-help tones.
- **NVDA's wording**: roles, states and messages come from NVDA's own `controlTypes` and `characterProcessing`, in NVDA's own translations (73 languages, compiled from NVDA's `nvda.po` files). Punctuation and symbol levels use NVDA's `symbols.dic`, and spelling uses NVDA's character descriptions.
- **NVDA's menus and screens**: the NVDA menu, the Exit dialog, the welcome dialog, Settings (in NVDA's categories), Input gestures, the Add-on Store, the Speech viewer and the Python console use NVDA's exact text, translated by NVDA's translators. In German, for example, they read "Einstellungen…", "Beenden" and "Sprachausgabe-Betrachter". The only additions are a short gesture or key hint under menu items, notes where a setting works differently on Android, a tutorial and a quick reference.
- **NVDA's Python console**: NVDA's own console code, running on the phone. See [The Python console](#the-python-console).
- **NVDA add-ons**: many NVDA add-ons load, with a compatibility layer for the NVDA and Windows modules they import, and you can browse and install from NV Access's online Add-on Store list. See [Add-ons](#add-ons).
- **NVDA's commands**: touch gestures follow NVDA's touch-screen commands, and a Bluetooth or USB keyboard gets NVDA's keyboard commands with Insert or Caps Lock as the NVDA key, plus single letter navigation.

Speech comes from any Android text-to-speech engine you have installed (the phone's default, or one you choose in Settings).

**Licence:** GPL version 3 or later, because every APK contains eSpeak NG (GPL v3 or later) alongside NVDA's GPL v2-or-later code. See [LICENSING.md](LICENSING.md) for the details and for what that means for redistribution.

## Installing beside the original Nvidiator

This port installs as `com.irondonkey.nvidiator.sidebyside`, so it can sit on the same phone as the
original author's build of Nvidiator, which uses `com.irondonkey.nvidiator`. They are two separate
apps: settings, add-ons, the NVDA folder and the extracted Python files do not carry across between
them, and the accessibility shortcut points at whichever screen reader you choose in Android's
accessibility settings. To give this build the permission for the one-step TalkBack switch, use its
own package name, which the app prints in Settings, Add-ons:

```
adb shell pm grant com.irondonkey.nvidiator.sidebyside android.permission.WRITE_SECURE_SETTINGS
```

## What was new in 2.0, and why it is a massive upgrade

- A real wx layer. Add-ons draw their own windows, menus, lists, buttons and settings panels, and they work.
- Add-on settings save to disk and come back after restart.
- Wiki Fusion shows its results.
- Direct Boot: NVDA runs before the first unlock.
- Speech history, volume on the accessibility stream, and lift to type.
- Many more add-ons load.

## Changelog

### 7.4
- Removed the spoken All files access prompt at startup. Nothing is spoken and no settings screen opens when the screen reader starts. All files access is now an optional button in Settings, Add-ons, needed only for the NVDA folder in the file manager.
- At startup, Nvidiator says "Welcome to Nvidiator", using NVDA's welcome wording.
- The interface says Nvidiator instead of NVDA: the Nvidiator menu, Exit Nvidiator, Nvidiator Settings, the welcome and exit dialogs, spoken messages and the translations. Internal modules, gestures (kb:NVDA+...) and the add-on compatibility layer are unchanged, so NVDA add-ons keep working.
- Fixed Weather Plus failing to load: the Windows message-sound constants it uses (such as MB_ICONEXCLAMATION) are now provided by winsound, and a sound that cannot play no longer stops an add-on.
- Help now has NVDA's What's new and Welcome dialog items.
- The in-app changelog is up to date again, and the permissions note and NVDA folder messages are in English.

### 7.3
- NVDA menu now matches NVDA on Windows. Preferences: Settings..., Speech dictionaries, Input gestures..., then add-on entries. Tools: View log, Speech viewer, Add-on store..., Python console, Reload plugins, then every entry add-ons put under Tools, with sub-menus kept as sub-menus. Help: NVDA's entries, then add-on entries.
- Add-on settings panels show only as categories in NVDA's Settings; the separate add-on lists (Tools add-ons, Add-on commands, Health scan) are gone from the NVDA menu.
- New Tools > View log (NVDA's log viewer). Reload plugins says "Plugins reloaded".
- Removed the Wine-based DLL synthesizer bridge (wineSynth, Wine DLL proxy) and the Windows Games Runner add-on, its file picker mode, Winlator setup screen and install-packages permission. Leftover files from them are deleted on first start.

### 5.0
- **Custom Actions Double-Tap Fixed**: NVDA now handles double-tap directly on Android 11+, so swiping up or down to pick an action (such as Uninstall, Reply, or Add to Home screen) and double-tapping executes that action instead of opening the app or item.
- **Classic Windows NVDA eSpeak & 44+ Voices**: Built-in eSpeak now defaults to the classic Windows NVDA Max (`en+max`) voice with real inflection, clean audio startup/teardown, and 44+ selectable voices and variants in Speech settings.
- **Smoother, Faster Scrolling Without Jumping to Window Title**: Scrolling stays inside the active list or page instead of snapping focus back to the window title, with faster swipe response.
- **Improved Direct Boot Mode**: Hardened pre-unlock startup and eSpeak initialization so Direct Boot speaks reliably before first unlock.
- **Resource Monitor, NVDA Battery Report & Day of the Week Fixed**: Resource Monitor reports Windows 11 23H2 (`22631.4529`) with no missing revision error, NVDA Battery Report's Generate button creates and parses a real HTML battery report from Android battery data, and Day of the Week passes the picked date cleanly so it always speaks the right weekday.
