# Changelog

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
