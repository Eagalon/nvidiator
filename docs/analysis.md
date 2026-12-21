# Nvidiator 7.4: code analysis

Read-only review of `github.com/Eagalon/nvidiator` at commit `afab927`. Clean clone, 699 files, 58 MB working tree, one commit. Nothing was pushed, opened or changed.

The Python suite was run on Python 3.11.18 (installed for this; the box had 3.10, and NVDA's code needs 3.11 for `StrEnum`). No APK was built: this environment has no Android SDK, so everything below is read from the source plus the Python test runs. Section 6 lists exactly what that leaves unproven.

Line references are to the commit above.

---

## 1. Findings, worst first

Ordered by damage, not by how hard they are to fix. The first is wrong for every user every time the reader speaks; the next three are the ones that can leave someone holding a phone that says nothing.

### 1.1 Role and state wording is not translated at all

`src/main/python/utils/displayString.py` is a 15-line stand-in that replaced NVDA's `_DisplayStringEnumMixin` with:

```python
@property
def displayString(self):
    return self.name.replace("_", " ").lower()
```

That property never consults `_displayStringLabels`. So `controlTypes/role.py`'s `_roleLabels` (156 entries, translated in 73 languages) and `controlTypes/state.py`'s `_stateLabels` (51) are computed at import and then never used. `formatFields` and `isCurrent` are on the same base and are dead the same way.

Measured, not inferred:

| | Nvidiator speaks | NVDA says |
|---|---|---|
| `Role.CHECKBOX`, English | `checkbox` | `check box` |
| `Role.EDITABLETEXT`, English | `editabletext` | `edit` |
| `Role.CHECKBOX`, German | `checkbox` | `Kontrollfeld` |
| `State.CHECKED`, German | `checked` | `aktiviert` |
| `TextAlign.LEFT`, German | `left` | `left aligned` |

Role and state are the two things a screen reader says most. Every focus announcement is affected, in every language. Symbols, character descriptions, punctuation and the NVDA menus still translate correctly, so the regression is narrow in mechanism and total in effect: it is precisely the part the project exists to get right.

`tests/test_bridge.py` already catches it and fails 9 assertions on it, including the German one. That is why the file is red.

**Fix.** Restore the contract, not the file. Either reinstate NVDA's mixin, or make the two classes look up their label dict with the current behaviour as fallback:

```python
@property
def displayString(self):
    return self._displayStringLabels.get(self, self.name.replace("_", " ").lower())
```

Keep `self.name.lower()` as the fallback so a role with no label still says something. Then make `tests/test_bridge.py` pass, and add one assertion that is language-sensitive by construction (German `Kontrollfeld`) so a future stub cannot pass it. This is the cheapest real fix in the report and the one with the widest blast radius.

### 1.2 Add-ons execute from a folder with no prompt

`NvidiatorService.scanInbox` (line 4224) walks `/sdcard/NVDA/addons` and `/sdcard/NVDA/` every four seconds (`nvdaFolderTick`, line 4187) and calls `Addons.install` on any `*.nvda-addon` it finds, then restarts the add-on set.

There is no confirmation on that path. The confirm dialog with the summary and the permission list exists only in `InstallAddonActivity`, which is the "open with" route. The folder route is unconditional.

That means: anything that can write a file into a user-visible folder gets arbitrary Python executed inside a process holding an accessibility service (every screen, every app), `MANAGE_EXTERNAL_STORAGE`, the clipboard, the microphone and network via the bundled `requests`/`cryptography`. A downloaded file moved into `NVDA/addons` by a file manager is enough. So is any other app that has been granted All Files access.

This is the highest-severity item in the report and the lowest-effort fix, because the machinery to ask already exists.

**Fix.** Route `scanInbox` through the same confirmation `InstallAddonActivity` uses, or add a preference that defaults to off ("Install add-ons dropped in the NVDA folder"). Announce the file by name and ask, exactly as the open-with path does. Two smaller things worth doing in the same pass: record the file's hash alongside the name/size/date key so a replaced package is not silently trusted, and log every folder install to the run log with the path it came from.

### 1.3 A dead TTS engine is silent, permanent and never reported

`Speech` sets `failed` only inside the `TextToSpeech.OnInitListener` (`Speech.java:57`). Once init succeeds, nothing watches the engine again. `speakRaw` calls `tts.speak(...)` with no guard, so a dead engine throws, and that throw is swallowed by the `catch (Throwable)` in `onAccessibilityEvent` (`NvidiatorService.java:601`). Every later announcement fails the same way.

The result: the reader goes mute, the log fills with stack traces, and nothing speaks, beeps or otherwise tells the user. `speech.restart()` is reachable only from `onSpeechReady` (init-time failure, line 293) and `exitCoreMode` (line 3615). There is no mid-session restart and no failure announcement.

The Python core has a watchdog and a recovery ladder. The voice has neither, and the voice is what the user actually notices.

**Fix.** Treat `tts.speak` returning `ERROR` (or throwing) as a failed engine: count failures, and after a small number in a window, `restart()` the engine once, and if that fails, fall back to eSpeak and say so in one short phrase. Also wire `UtteranceProgressListener.onError` to the same path; today it just calls `onDone`.

### 1.4 The watchdog cannot see the hang it is most likely to meet

`NvdaPy.call` is a blocking call into Python on the caller's thread with no timeout (`NvdaPy.java:186`). Add-on *events* are correctly offloaded to `pyThread` (`addonEvent`, line 426), but add-on *scripts* are not: `Addons.gesture` is called directly from the main thread at six sites (lines 1668, 2774, 2930, 2947, 2963, 2981), reached from `onGesture` and `onKeyEvent`. So add-on script code executes on the UI thread.

That contradicts `Addons.java`'s own comment: "Calls that run add-on code (start, restart, gestures) must run on the Python thread, not the main thread."

The watchdog's condition is "Python stopped answering": it pings, and counts missed beats. A pure-Python infinite loop does not stop other threads from running Python (I checked this on the box: a spinner in one thread does not prevent another thread from running a function), so `ping` keeps answering, `lastBeat` keeps advancing, and recovery never fires. The main thread stays stuck in the add-on's loop. The reader is dead until the app is force-stopped, and the user has no way to know why.

For the case the watchdog does catch, the timing from the code is roughly 50 s of missed beats, a 4 s stack join, a 30 s reboot join and a 20 s probe, so about 100 s of silence before the process is killed.

**Fix.** Two separate things. Move `Addons.gesture` onto `pyThread` (or a dedicated add-on executor) and post the result back, so a stuck add-on costs the phrase, not the UI thread; that also matches how events already work. Then give the watchdog a second signal that a pure-Python loop cannot fake: track the age of the oldest in-flight call *from the main thread* (`inflight` already keys on thread id) and recover when a main-thread call has been outstanding for more than a few seconds.

### 1.5 The recovery path's own voice is not in the repo

`ensureEspeakData` (`NvidiatorService.java:4703`) unpacks `assets/espeak-ng-data.zip` on first use. That file is not in the repo, is not in `.gitignore`, and nothing in `build.gradle` or `tools/` produces it.

`src/main/jniLibs` contains `arm64-v8a` only (`libespeak-ng.so`, `libpcaudio.so`, `libc++_shared.so`), while `abiFilters` and the abi splits ship an `x86_64` APK too.

So a clean-clone build has no eSpeak voice data on any ABI, and no eSpeak libraries on x86_64. Three things depend on that data and all degrade silently to the phone's TTS engine:

- core mode's first choice of voice (`speak`, line 368: "eSpeak speaks first, the phone's synthesizer second")
- Direct Boot speech before the first unlock (`speakDirectBoot`, line 4618), which is the case eSpeak exists for, because the TTS engine's data is on the encrypted partition
- the built-in eSpeak synthesizer in Preferences, which is what the 5.0 changelog advertises

`tests/test_espeak.py` and `tests/test_v22_espeak.py` fail on this for the same reason ("The eSpeak files are not ready yet").

**Fix.** Commit the data zip, or add a gradle task that fetches and packs it, and document the ABI story: either drop `x86_64` from the splits or add the x86_64 `jniLibs`. Then assert in the test suite that `assets/espeak-ng-data.zip` exists and that `espeakBridge.selfTest` passes, so a missing data file is a red test rather than a silent fallback.

### 1.6 Smaller defects worth the same commit

- **`library.json` offers three bundles that do not ship.** 23 entries, 20 bundles. `navSounds`, `phoneticPunctuation` and `clock` have no file in `src/main/assets/addonLibrary`, so the offline library lists entries that cannot install. `tests/test_v30_upgrades.py` and `tests/test_v35_deep.py` both die at line ~120 on the missing `navSounds`, and they are the two biggest test files in the repo (55 and 41 assertions). Either add the bundles or drop the entries and regenerate.
- **Three test files print FAIL and exit 0.** `test_menu_placement` (2), `test_v21` (2), `test_v22_enums_behaviors` (4). A CI wired to exit codes calls them green. Give every file the same `sys.exit(1 if fails else 0)` tail that `test_bridge.py` has.
- **The stub accountability is not reaching the store.** `compat._note()` records which Windows stand-ins an add-on touched, and `unsupportedFor()` is meant to surface them. `tests/test_compat.py` fails both "Windows-only winVersion branch did nothing" (the Windows branch ran and spoke) and "store is told which parts do nothing" (`unsupportedFor` returned nothing for that same add-on). The mechanism is the mitigation for the `winVersion`/`buildVersion` lies below, and it is not firing.
- **Two pinned lies that will rot.** `winVersion.getWinVer()` returns Windows 11 23H2 and `buildVersion.version` claims NVDA 2025.3. Both are deliberate and both are reasonable for compatibility, but add-ons gate on them, so the failure mode is an add-on taking the modern branch and finding stubs. Keep them, but make sure 1.6's third bullet works, so the store can label the add-on `partial` when it happens.
- **The app's own chrome is English only.** 341 `getString(R.string.*)` calls against 28 `UiText.get` calls (the path that pulls NVDA's translations). `src/main/res` has `values/` and nothing else. So the NVDA menus and dialogs translate, and the settings panels, add-on screens, recovery screen and watchdog messages do not. `Nodes.fallbackDescribe` is English-hardcoded too, which means core mode speaks English whatever the user's language is.
- **`InstallAddonActivity.java` is the only Java file without a GPL header.**
- **`addonAudit.json` at the repo root** is a build artefact that leaks a developer path (`/home/user/project/nvidiator-android-0.2/...`) and an old project name. Delete it or move it under `build/`.
- **The 15-second safety net reads badly for a blind user.** If no engine ever starts, `onServiceConnected` plays an error sound and calls `disableSelf()` after 1.5 s, with no spoken explanation. Better than leaving a dead service holding touch, but it turns the screen reader off on someone who cannot see why. One spoken sentence before it does that would cost nothing.

---

## 2. Architecture as built

### The Java to Python boundary

One global `PyObject` holding `nvidiator.bridge`, and JSON in, string out. `NvdaPy.call` (`NvdaPy.java:186`) is `bridge.callAttr(name, args)` and `toString()` on the result. Nodes never cross as objects: the Java side serialises an `AccessibilityNodeInfo` with `Nodes.toJson` and gets back a finished phrase.

Everything that decides what to say goes through that path, synchronously, from the main thread: `describe`, `describeFocus`, `stateSpeech`, `processSymbols`, `filterSpeech`, `speakCharacter`. There is no timeout anywhere. Python latency is UI latency, and a Python deadlock is a UI deadlock. That is the structural cause of 1.4.

Around it, `NvdaPy` does the things that make this survivable: `ensure()` retries three times with 1.5 s gaps; `frozen` makes every call return `null` immediately once the watchdog has given up, so the reader keeps moving; `rememberFrozen`/`SKIPPABLE` remembers which heavy job froze the app last time and skips it once on the next attempt.

### What is NVDA's code, what is a shim, what is stubbed

231 Python files, 78 of which carry NV Access copyright headers. I diffed three against `nvaccess/nvda` `release-2025.3`:

| File | Diff | Reading |
|---|---|---|
| `controlTypes/role.py` | 11 lines of 577 | NVDA's file, typing modernised. Genuinely theirs. |
| `characterProcessing.py` | 135 lines of 961 | NVDA's, with local adaptations. |
| `utils/displayString.py` | replaced outright | The regression in 1.1. |

All 38 Java files (13,058 lines) are first-party.

The Windows emulation layer, which is the interesting part:

- `nvidiator/compat.py` is the centre, 1,586 lines: the `Stub` object, the lenient-module finder, the ctypes/`windll` stand-ins, `CallLater`/`callAfter`, and the config submodule stand-ins.
- `nvidiator/winApi.py` (907), `winUser.py` (525), `winreg.py` (346), plus `comtypes/`, `win32com/`, `winBindings/`, `IAccessibleHandler/`, `UIAHandler/`.
- `wx/__init__.py`, 4,848 lines: a hand-written wx stand-in that records widget state and has Java draw it as a real form through `WxFormActivity`. Not copied from wxPython, so no wxWindows obligation.

The `Stub` design is better than most shims of this kind. It is falsy, empty and zero; `__str__` returns `""` so it never makes the reader say something strange; `__fspath__` returns the add-on data folder, so a stub passed where a path is expected still lands somewhere writable; `__mro_entries__` gives each stub path its own subclass so multiple inheritance keeps a valid MRO; every call is recorded through `_note()`.

Where it lies on purpose, and what that costs:

- `winVersion.getWinVer()` returns Windows 11 23H2 (22631.4529), and `_WinLib` returns `0` for anything it does not implement.
- `buildVersion.version` is `2025.3`, `version_year` 2025.

Both are the right call for compatibility and both mean an add-on takes its modern-Windows branch and then calls functions that do nothing. The intended mitigation is `_note()` plus `unsupportedFor()` so the store marks the add-on `partial`. Per 1.6 that mitigation is currently failing its own test.

### State sharing

Java owns the live state: focus and navigator nodes, `Prefs` in SharedPreferences, the gesture map, the add-on set flag, core-mode flags. Python owns NVDA's config tree, the translations and the add-on runtime. Only five settings cross the boundary at init (`applyConfig`: symbolLevel, reportObjectPositionInformation, reportObjectDescriptions, speakTypedCharacters, speakTypedWords); everything else is read Java-side and passed per call. Add-on settings persist in `addons/.settings.json`.

### Recovery architecture

The best work in the repo. `watchdogLoop` (line 4382) probes `ping` every 5 s, counts missed beats (50 s normally, 4 minutes when a known-heavy job is in flight), skips while the screen is off, the device is idle or the process was frozen, and dumps Java and Python stacks before acting. Recovery escalates: `reboot()` inside the interpreter, then a process kill guarded to once per two minutes, then core mode. `probeCore` keeps a wedged core from costing anything but its own thread. Core mode keeps navigation in plain Java and puts Recovery at the top of the NVDA menu.

Unattended escape routes that exist and work without Python: the NVDA menu's Recovery entry whenever `isInCoreMode()`; `RecoveryActivity` removing add-ons on disk and rebooting the core; four four-finger swipes up within 3 s to hard-restart; Ctrl+Alt+Shift+Backspace to open Recovery directly. `TalkBackSwitch` needs `WRITE_SECURE_SETTINGS`, which only adb grants, so it is not an escape route for a normal user, and the code says so.

The gap is 1.4: the ladder catches a core that cannot answer, not a main thread stuck inside an answering core. And 1.3 and 1.5 mean two of the three fallbacks may not have a voice.

---

## 3. The add-on trust boundary

Add-ons are arbitrary Python in the same process. No sandbox, no signing, no per-add-on permissions.

**What an add-on can reach**, through `nvidiator/androidApi.py`:

- the accessibility node tree of every app: focus, navigator, foreground, ancestors, and `performAction` on any node, so it can click and drive other apps
- the clipboard, read and write (`getClipData`, `copyToClip`)
- the whole screen as text (`screenText`) and as PNG (`takeScreenshot`)
- the microphone (`micOpen`, no gate beyond the app-level `RECORD_AUDIO` grant)
- URLs and files (`openUrl`, `openPath`), plus the form and markdown-help UI
- plain Python: `socket`, `urllib`, and the bundled `requests`, `cryptography`, `lxml`, `numpy`
- with `MANAGE_EXTERNAL_STORAGE` granted, the whole shared storage tree

**What constrains it.** Structurally, very little:

- `addonAnalysis.py` is a compatibility checker (will it import, will it do useful work), not a security check. That is the right scope for it, but nothing else is doing security.
- The install dialog's permission list is read from an optional `[permissions]` section of the add-on's own `manifest.ini` (`addonHandler.py:636`). It is self-declared, so an attacker's package omits it. None of the 21 bundled add-ons declares one, so the list is always empty in practice.
- Android permissions are app-wide, so one add-on's granted mic, camera or location is every add-on's.
- What is real: `storeClient` verifies SHA-256 against the NV Access catalogue (`storeClient.py:356`) and refuses non-HTTPS redirects; `installBundle` has a correct zip-slip guard (realpath containment). Those are good and worth keeping.

**The bundled set**, which a user gets without choosing: 20 third-party packages in `src/main/assets/addonLibrary` (indexed 23, three missing, per 1.6), plus `src/main/assets/addons/youtubeSkip.nvda-addon`, first-party, installed automatically on first run via `installDefault`. `youtubeSkip` starts a daemon thread that calls `autoClick.findAndClick` every 1.2 s against `com.google.android.youtube` with a fixed list of skip wordings. It is scoped politely (package-locked, wording-locked, toggleable with NVDA+shift+y), but it is a background clicker that ships on by default and the user did not ask for it. Worth a deliberate decision rather than a default.

I found nothing overtly hostile in the 20 bundled packages. `scripts/auditAddons.py` is a developer sweep for load failures, not a gate.

---

## 4. Licence, on the facts

**The app is clean.** Top-level `LICENSE` is NVDA's licence in full, GPL v2 or later with both exceptions. 37 of 38 Java files carry a GPL v2 header. 206 of 231 Python files mention the GPL, and the NVDA-derived ones keep their NV Access copyright notices, which is the attribution GPL asks for. `configobj/` is BSD-3 with its header intact. `wx/` and `audioop.py` are reimplementations, not copied wxPython or CPython code.

**The wheels are fine.** 17 `chaquopy_*` wheels, and the licence text travels inside most of them: libiconv carries COPYING and COPYING.LIB (LGPL), libjpeg `LICENSE.md`, libpng `LICENSE`, libtiff `LICENSE.md`, libxml2 `COPYING`, libgfortran `LICENSE.txt`. Redistributing the wheel redistributes its terms. The one gap: the freetype wheels carry only `METADATA`, no licence text (freetype is FTL or GPLv2). OpenBLAS is BSD.

**The real gap is the 21 bundled add-ons.** One of 21 declares a licence (`instantTranslate`: `license = GPL v2`, `licenseURL`). Four carry copyright headers in their source. None ships a LICENSE or COPYING file. Three (`batteryChime`, `lockChime`, `nvChime`, all authored "Leo") have no author URL and no licence statement anywhere.

NVDA add-ons are conventionally GPL v2 and NVDA's add-on guidelines expect a GPL-compatible licence, so this is probably fine in fact. The repo does not record it and cannot demonstrate it. For a public repo redistributing other people's work, "GPL by convention" is the gap. A `licenses/` directory or a NOTICE with each bundle's name, author, source URL and licence closes it, and it is an hour of work.

---

## 5. Build and test

**Build, read from the repo (not attempted).**

Present and correct: gradle wrapper 9.6.1 with `gradle-wrapper.jar` committed, AGP 9.3.0, Chaquopy 17.2.0 on Python 3.13, compileSdk 36, minSdk 24, `namespace` and `applicationId` both `com.irondonkey.nvidiator`, versionCode 74. Assets are committed, so there is no asset-generation step.

Missing for a clean build:

- `assets/espeak-ng-data.zip` (1.5, and nothing builds it)
- `x86_64` `jniLibs`, while the abi splits produce an x86_64 APK
- a `python3.11` on PATH, or `python.build` in `local.properties`, as the gradle comment says
- network at build time for the pip set: `wheels/` holds only the 17 chaquopy native wheels, not numpy, lxml, cryptography or Pillow
- any signing config, so release output is unsigned. `local.properties`, `*.keystore` and `signing.properties` are gitignored, correctly.

**The Python tests run without a device, and they do not pass.**

31 files, plain scripts, no pytest, no conftest, no runner. On Python 3.11.18: **9 exit 0, 22 exit non-zero, 493 PASS lines, 34 FAIL lines.**

| Cause | Files | Which |
|---|---|---|
| needs `/tmp/targets/*.nvda-addon` (machine-local bundles) | 11 | v22_buttons, v22_nav, v25_battery, v25_speech, v25_speechhistory, v26_remove_update, v26_weather, v26_wikifusion, v27_audiothemes, v27_navsounds, v27_sound |
| needs `addonLibrary/navSounds.nvda-addon` (missing from repo) | 2 | v30_upgrades, v35_deep |
| needs eSpeak data (missing from repo) | 2 | espeak, v22_espeak |
| real assertion or import failures | 7 | bridge (9 fails), blocks (2 + `ModuleNotFoundError: globalPlugins`), compat (2), dialogs (1), analysis (1), soundpack (`IndexError`), fleet (2 of 16 real add-ons) |

Separately, three files print FAIL and still exit 0 (`test_menu_placement` 2, `test_v21` 2, `test_v22_enums_behaviors` 4), so a CI on exit codes calls 12 files green while 8 assertions fail.

**What the suite actually covers**, when it can run: the Python compatibility layer, and it covers it well. The wx form bridge, add-on install and load, the store client, the health scanner, symbol and character processing, speech history, the analyser. What it does not touch at all is the Java half, which is where the threading, the recovery ladder and the service lifecycle live, and that is where 1.2, 1.3, 1.4 and 1.5 all sit.

**Code concentration.** `NvidiatorService.java` at 5,101 lines is the debt: one class is the accessibility service, the speech pipeline, gesture and key dispatch, the clipboard, battery, audio streams, a PCM player, the microphone, screenshots, screen text, file and directory pickers, the wx form host, the watchdog, core mode, eSpeak, the NVDA folder scanner and the add-on event fan-out. `WxFormActivity` at 1,532 is big but coherent (a widget renderer). `SettingsActivity` 746, `Nodes` 577. The other 34 files are 25 to 400 lines and mostly do one thing. The concentration is real but it is one file, not the codebase.

---

## 6. What I could not establish

- No APK was built or run. The watchdog timing arithmetic, the ANR behaviour of a blocked main thread, and the eSpeak failure at runtime are read from the code, plus one local check that a pure-Python loop does not starve other threads of the interpreter.
- Whether an add-on hanging on the main thread produces an Android "not responding" dialog is device behaviour I did not test.
- The 84 add-ons that `addonAudit.json` reports as loading were not audited. Only the 21 bundled ones were read.
- Whether each bundled add-on's author actually licensed it for redistribution is not in the repo. I report what the repo records, which is almost nothing.
- The `x86_64` story is inferred from the absence of `jniLibs/x86_64` plus the presence of the abi split. I did not build the x86_64 APK to confirm eSpeak is missing from it.
