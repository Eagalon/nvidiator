# TalkBack and its forks: what Nvidiator can take

Read-only study of four screen readers, done to answer one question: what is genuinely better in them than in Nvidiator, and what of it can cross over. Nothing was pushed, opened or changed in his repo. The three public trees are git submodules under `references/`, pinned to the commits this study read; this document is the deliverable.

## 1. What I looked at

| Project | Source | Size (file content) | Licence | Notes |
|---|---|---|---|---|
| TalkBack | `github.com/google/talkback`, cloned at HEAD | 59 MiB, 4,089 files | Apache 2.0 | The upstream. Everything else here derives from it. |
| Backtalk | `github.com/trypsynth/backtalk` | 68 MiB, 4,993 files | Apache 2.0 | Fork of TalkBack: speed, more control, scripts. Maintained by Tryp, merges each TalkBack release. |
| SandFly | `github.com/aaron-gh/SandFly` | 163 MiB, 10,719 files | Apache 2.0 | Fork of Backtalk: the largest feature set of the three, Kotlin-heavy (88 Kotlin files, 365 Java). |
| Talk Forward | `app-suite.eu/talkforward` | not available | closed | No source published. See section 2. |

Both forks keep TalkBack's Apache 2.0 licence file intact and add their own copyright lines, so the whole family is Apache 2.0 code. That matters for section 7.

They are in `references/` as git submodules, pinned to the commits above, so nothing is vendored: the trees are not in this repository's history, and a plain clone fetches none of them. `git submodule update --init --recursive` materialises them.

## 2. Talk Forward: no source, and that is now established

What the site and the changelog say, read today:

- The product page offers an APK download, a changelog, and a desktop companion. There is no source link, no repository link, and no "open source" claim anywhere on it. The footer says "© 2026 app-suite.eu. All rights reserved."
- The changelog's own "Licences and credits" entry (version 26.11.2) says Talk Forward "is built on Google's TalkBack and includes code from two other projects". It credits Backtalk for "speaking sooner when a swipe scrolls a list, from Aaron Hewitt's contribution", and SandFly, "Aaron Hewitt's project", for "low-latency audio, and the idea behind the prepared swipe". It says the credits and the full licence texts are on a "Licences and credits" screen inside the app, which is where the Apache 2.0 attribution obligation is being met.
- The same entry says "The source code of the LGPL braille libraries, liblouis and BRLTTY, is published as used in the app", with the link on that in-app screen. That is the LGPL obligation, met in-app, for the libraries only.
- A GitHub search for a Talk Forward repository returns nothing, and the site links to no code host.

So: Talk Forward is a closed-source product built on Apache 2.0 code, with its attribution and LGPL obligations discharged in-app rather than in a repository. Its own code cannot be read, borrowed or verified. What can be taken from it is what its changelog documents as behaviour: the latency numbers, the prepared-swipe idea, the braille display model list, the on-screen braille keyboard's gesture set, the rotor and profile design. Those are ideas, not code, and section 6 treats them that way.

This also answers the practical question he will ask: there is nothing to clone, so no port is possible from Talk Forward. Anything in it that is worth having is either in its ancestry (TalkBack, Backtalk, SandFly, all public) or is visible only as behaviour.

## 3. Braille

This is the biggest single gap, and the good news is that it is the one with the most reusable public code.

### 3.1 How TalkBack actually does it

TalkBack's braille is five Gradle modules plus two native libraries, and it is not a thin wrapper:

| Module | Java files | Java lines | What it is |
|---|---|---|---|
| `braille/translate` | 17 | 1,688 | JNI wrapper over liblouis, table loading, translation results, UEB grade 1 and 2, French and Spanish specifics |
| `braille/brltty` | 47 | 4,062 | JNI wrapper over BRLTTY, plus the Java side of display connection and device naming |
| `braille/common` | 76 | 10,787 | Renderer, input events, key bindings, braille cells and text alignment, preferences shared by display and IME |
| `braille/brailledisplay` | 94 | 17,759 | Connection managers (USB, Bluetooth, HID, direct-to-device), display manager, settings UI, analytics |
| `braille/brailleime` | 60 | 13,910 | The on-screen braille keyboard, as an `InputMethodService` |
| `braille/interfaces` | 12 | 1,229 | The interfaces the service implements |
| **Total** | **306** | **49,738** | plus 208,194 lines of C and headers, which is BRLTTY's drivers and liblouis itself |

Versions and content, read from the tree:

- **liblouis 3.35.0**, vendored with its own build (`Android.mk`, `Application.mk`) and 240 table files, 9.3 MB. The Java side is `LibLouis.java`, `LibLouisTranslator.java`, `TableLoader.java`, `ExpandableContractedTranslator.java`.
- **BRLTTY**, vendored whole: `third_party/brltty/Drivers/Braille/*` has a directory per display family (Albatross, Alva, B2G, Baum, BrailComm, BrailleLite, BrailleMemo, BrailleNote, Braudi, Canute, Cebra, CombiBraille, DotPad, EcoBraille, EuroBraille, and so on). The wrapper is `BrlttyWrapper.c` plus `bluetooth_android.c` and `hid_android.c`.
- **Transport**: USB through `UsbManager`, finding the HID interface and using bulk transfers (`UsbConnectManager`); Bluetooth through RFCOMM sockets with the standard SPP UUID (`BluetoothDevices.createInsecureRfcommSocketToServiceRecord`), not through the `BluetoothHidHost` profile. There is also a `hid` package in the connection layer. Backtalk and SandFly extend this: SandFly adds braille displays that connect over HID and displays provided by other apps.
- **The keyboard is a separate service.** `braille/brailleime` is an `InputMethodService` with its own manifest, its own settings screen, its own gesture layer (`BrailleImeGestureController`), and its own keyboard view. The user has to enable it as an input method, which is why it has an onboarding flow of its own.

### 3.2 What Nvidiator has today

Less than the plan assumed, and that correction matters. `src/main/python/braille.py` is 90 lines, `brailleInput.py` 43, `brailleTables.py` 30, `brailleViewer.py` 16: 179 lines of stubs, not NVDA's braille implementation (which is thousands of lines and a driver framework for Windows serial and HID devices). Nothing in the 38 Java files references braille, and `nvidiator/bridge.py` has no braille entry point.

So braille is not "nearly there, needs wiring". It is absent, and NVDA's Python braille would not help much even if it were complete, because the part that is missing is the Android side: enumerating and opening a display, writing cells, reading keys. That is Java work no matter whose code you start from.

### 3.3 What a port actually involves

Five separable pieces, in increasing cost:

1. **Translation.** liblouis built with the NDK, exactly like espeak-ng is being built now, plus the 240 tables. The wrapper surface is small (`lou_translateString`, table resolution, emphasis and capital handling). One to two weeks, and it is the same shape of work as the eSpeak build already in flight.
2. **Display output.** A connection layer (USB HID and Bluetooth RFCOMM at minimum) and a renderer that turns the focused item and its surroundings into cells, handles panning, and follows focus. Nvidiator already has the node tree as JSON in Java (`Nodes.java`), which is what a renderer needs, so this can be built in Java without touching Python. Two to four weeks for a first working version against two or three HID displays.
3. **Display input.** Routing keys, braille keyboard input from the display, and the key bindings layer. TalkBack's `braille/common` is the model: a key binding table per display, then a mapping to commands. Two to three weeks.
4. **Driver breadth.** TalkBack gets its long device list from BRLTTY. Reusing BRLTTY (LGPL, see section 7) means vendoring 200,000 lines of C and its build, and accepting that most of it is for hardware almost nobody has. Supporting HID braille displays directly covers the modern devices with a fraction of the code. A decision for him, not a technical necessity.
5. **On-screen braille keyboard.** An `InputMethodService` with a six or eight dot layout, gestures for space, delete, newline and submit, and a command mode. SandFly and Talk Forward both treat this as a first-class feature, and for a phone user with no display it is the more useful half of braille. Two to four weeks for a solid version.

A credible braille v1 (liblouis, HID displays, on-screen keyboard, no BRLTTY) is eight to twelve weeks. TalkBack parity, meaning the long tail of serial and RFCOMM displays, is months more and is worth doing only if he hears from users who own those displays.

### 3.4 What is genuinely better, and what is just different

Genuinely better than nothing: TalkBack's separation of translation (liblouis) from transport (BRLTTY or HID) from rendering, which is why Backtalk and SandFly can add display types without touching the renderer. Copy the seam, not the code.

Different rather than better: BRLTTY's breadth. It exists because desktop Linux needed every serial display ever made. A phone in 2026 needs HID over USB and Bluetooth, and the newer notetakers.

Worth stealing outright: SandFly's and Backtalk's braille keyboard gestures, and SandFly's "displays from other apps" idea (a bound service with a permission, so a notetaker's own app can supply its display). That last one is a cheap way to cover hardware without writing drivers, and it fits Nvidiator's add-on model better than a C driver tree does.

## 4. Speed and responsiveness

### 4.1 What TalkBack already has

The parts of TalkBack that matter here are in `utils/output`: 28 files, 12,503 lines.

- `SpeechController` / `SpeechControllerImpl`: queues, interrupts, splits long text, tracks utterance state.
- `FeedbackController`: the pipeline that decides what to say, with feedback policies for interruption and deduplication.
- `FailoverTextToSpeech`: holds several engines, watches `UtteranceProgressListener`, and switches engines when one stops answering. This is the class Nvidiator is missing entirely: Nvidiator's `Speech.java` is 385 lines and watches nothing after init.
- `SpeechCacheManager` and `SpeechCacheController`, with `AudioTrackSpeechCachePlayer`: synthesise to a file ahead of time, then play the audio through an `AudioTrack` instead of asking the engine again. That is how "the next swipe speaks instantly" is possible at all.
- `PrimesController`, `LatencyExtension`, `EventLatencyLogger`: named timers for gesture-to-speech, TTS delay, end-to-end latency, focus restore. TalkBack measures its own latency in the field; Nvidiator measures nothing.

### 4.2 What Backtalk adds

From `docs/features.md` (818 lines) and its changelog: speak the item as soon as focus is set rather than waiting for the app to confirm it; prepare the next and previous items while the current one is being read; speak a list item without waiting for the scroll to finish; shorter focus delay (200 ms default, down from TalkBack's 300); drop the usage hint when an item is activated; let the first item interrupt the window name; a low-latency audio path; send long text a sentence at a time for engines that cannot stop mid-paragraph; process accessibility events in 16 ms slices so gestures get through in busy apps.

### 4.3 What SandFly adds, with its own measurements

These are SandFly's numbers from `differences.md`, on named hardware. They are the most useful thing in either fork because they say what each technique is worth.

| Technique | Before | After |
|---|---|---|
| Swipe to start of speech, Galaxy Z Fold7 | ~68 ms | ~39 ms |
| Swipe to start of speech, web page in Chrome | 64 ms | 10 ms |
| Swipe to start of audio, web page | 126 ms | 55 ms |
| Double-tap to hearing the new state ("On") | ~1.2 s | ~40 ms |
| Prepared next item, swipe to speech | ~60 ms | ~33 ms, used on 4 of 5 swipes |
| Low-latency audio path, sound or speech to speaker | 60 to 70 ms | ~21 ms |
| Swipe that scrolls a partly visible item | ~310 ms | ~60 ms |
| Swipe that scrolls a whole page | ~320 ms | ~140 ms |
| Longest pause while swiping, reading order reused | ~450 ms | ~150 ms |
| Engine that stops reporting for 3 s | stays silent | switches to the next engine |

It also fixes specific pathologies worth knowing about: reading order rebuilt three times per swipe, focus searches repeated after a page change, scroll events searched for on every event instead of after the scroll stops, and a backlog of accessibility events blocking gestures for up to 3 seconds.

### 4.4 Which of it transfers to Nvidiator

Transfers directly, all in Java, no Python changes:

- **Engine failover.** TalkBack's model, and SandFly's 3-second rule, are a better answer to finding 1.3 than a restart ladder. Nvidiator should hold the current engine plus one fallback and switch on silence.
- **Low-latency audio.** A single `AudioTrack` at the device's native sample rate with `PERFORMANCE_MODE_LOW_LATENCY`, playing synthesised speech and Nvidiator's own sounds. Nvidiator already has an `AudioTrack` path for PCM and for sounds, so this is closer than it looks. This is where 40 ms of the 60 to 70 goes.
- **Speech cache and prepared item.** Prefetch the description of the next and previous sibling while the current item is being read. Nvidiator's descriptions come from Python, so the prefetch is a background `describe` call; if the Python call is fast, this is cheap to build and worth 20 to 30 ms.
- **Speak on focus set.** Nvidiator decides what to say in `onAccessibilityEvent`; whether it waits for the app's confirmation is a matter of which event it speaks on. Worth measuring before changing.
- **Latency instrumentation.** Named timers for gesture to speech start, describe call duration, TTS first-audio, and end-to-end. Without this, none of the above can be shown to help.
- **Small fixes with outsized effect.** Drop the usage hint on activation, let the first item cut off the window name, make focus delay a setting, process events in slices.

Transfers only with rework, because the architecture differs:

- **Reading order reuse and next-item-near-focus.** These depend on TalkBack's `AccessibilityNodeInfo` traversal helpers and its own tree cache. Nvidiator has `Nodes.java` and a Python describe path; the idea transfers, the code does not.
- **Scroll-ahead.** SandFly polls on each frame until the list stops, capped at about 300 ms. Nvidiator can do the same in Java, but its speech is composed in Python, so the timing budget is different.

Does not transfer at all:

- The actor and feedback pipeline. Nvidiator's phrases are strings composed in Python and spoken by a small Java class. Porting TalkBack's pipeline would mean rebuilding Nvidiator's speech path around it, which is a rewrite, not a port.
- Anything tied to Google services, Gemini, or Play-only distribution.

One Nvidiator-specific caution: before optimising the speech path, measure where the milliseconds actually go. Each announcement costs a JSON serialise, a Python call, a string return, and an engine call. The engine is likely 60 to 70 ms of it; the Python call is probably single-digit milliseconds, but nobody has measured it, and the first step is to find out rather than assume.

## 5. Other things worth taking

- **Sandboxed scripting with declared permissions** (Backtalk). Scripts are JavaScript on QuickJS, in a sandbox with no file system, no Java classes and no Android access, installed with a manifest that lists the permissions they want and a dialog that shows them. This is the shape Nvidiator's add-on capability model should take, without adopting QuickJS or JavaScript. Backtalk also runs a curated script source list (GitHub, GitLab, Codeberg, Gitea, Bitbucket), which is the provenance model the add-on store lacks.
- **A braille display provided by another app** (Backtalk and SandFly). A bound service with a permission, so a notetaker's own app can supply its display. Cheap coverage for hardware without drivers, and it fits Nvidiator's add-on system.
- **Settings search, settings profiles, voice profiles, per-app gestures, custom labels, gesture profiles.** All present in one or both forks, all cheap in Nvidiator's Java UI, and all things users ask for. SandFly's "defaults that differ from TalkBack" table is a good read on which defaults actually annoy people (focus delay, window names, formatting).
- **TalkBack's own accessibility of its UI**: `AccessibilityOverlayKeyboardView`, the settings fragments, the tutorial. Worth reading as a worked example when Nvidiator does its own accessibility pass.
- **Keyboard and keymap handling**: SandFly ships keymaps from VoiceOver, NVDA, JAWS and Orca, and an input method for physical keyboards. Nvidiator already has NVDA's keymap; the others are a cheap addition for people coming from another reader.

Not worth taking: SandFly's AI features (cloud services, against Nvidiator's no-network stance), its dozens of extra settings as a set (feature sprawl), and Talk Forward's paid AI credits model.

## 6. What is better versus what is merely different

Genuinely better, and worth the work: engine failover, low-latency audio, speech cache with prepared items, latency instrumentation, the translation/transport/render seam in braille, and the sandboxed-scripting permission model.

Different, not better: BRLTTY's driver breadth (a desktop-Linux inheritance), TalkBack's pipeline architecture (a consequence of having dozens of contributors and a policy engine), SandFly's settings count (a power-user product for a power-user author), Talk Forward's VoiceOver-style gesture model (a taste decision, and one some users strongly prefer).

Worse, and worth avoiding: SandFly's event-slicing workarounds exist because TalkBack handles events on one thread with a large backlog; Nvidiator should not need them if its Python calls carry deadlines. Backtalk's script sources install code from arbitrary public repositories, which is exactly the model Nvidiator's folder watcher is being fixed to stop doing.

## 7. Licensing, on the facts

| Component | Licence | Verified from |
|---|---|---|
| TalkBack, Backtalk, SandFly | Apache 2.0 | `LICENSE` in each clone |
| liblouis 3.35.0 | LGPL 2.1 or later | liblouis `License.md` |
| BRLTTY | LGPL 2.1 or later | BRLTTY reference manual, section 1.1, and `LICENSE-LGPL` |

What that means for a GPL v3 or later Nvidiator:

- **Apache 2.0 code can go into a GPLv3 work.** Apache 2.0 is one-way compatible with GPLv3: the combined work is distributed under GPLv3, the Apache parts keep their notices, and the Apache patent grant carries through. What must travel: the Apache licence text, the copyright notices, and any `NOTICE` file contents, plus a statement of what was changed. Copying a class or a module means keeping its header.
- **LGPL 2.1 libraries can be linked** from a GPLv3 program. The obligation is to allow relinking: ship the library as a separate `.so`, keep its licence text, and publish any changes made to the library itself. Both liblouis and BRLTTY are LGPL, not GPL, so neither adds a licence constraint beyond the one espeak-ng already imposes in Phase 8: the app goes out under GPL v3 or later either way, and these two only need their licence texts and relinking.
- **Nothing here is copyleft-incompatible.** The only real obligations are attribution and licence texts in the APK, which Phase 8 of the plan already calls for.
- **Talk Forward cannot be borrowed from at all.** Its code is closed; its attribution obligations are met in-app; its LGPL obligations cover liblouis and BRLTTY only. Ideas from its changelog are fair game, code is not.
- **Practical warning**: porting TalkBack classes means carrying Apache headers into a GPLv3 tree. That is fine and it must be done file by file, with a `NOTICE` naming Google and the fork, or the first licence review will stop it.

## 8. What I would do, in order

1. **Measure first.** Named timers for gesture-to-speech, describe call, TTS first-audio, end-to-end. A day, and it decides everything after it.
2. **Engine failover** (TalkBack's `FailoverTextToSpeech` model, SandFly's 3-second silence rule). This closes the worst hole in the product. The plan's 3.1 already calls for exactly this and names the same two models, so this is agreement rather than a correction: what the study adds is the evidence behind it, that `FailoverTextToSpeech` is the class Nvidiator is missing entirely (section 4.1), and that SandFly's three-second silence rule is where the timeout comes from.
3. **Low-latency audio path** with a single fast `AudioTrack`. Pure Java, no Python, and worth 40 ms of every utterance.
4. **Speech cache and prepared next item.** Worth 20 to 30 ms per swipe once the Python call is known to be fast.
5. **The small fixes**: focus delay setting, drop the hint on activation, first item cuts off the window name, event slicing only if the deadline work in 3.2 does not already fix it.
6. **Braille, in this order**: liblouis build (same shape as eSpeak), on-screen braille keyboard, HID display output, display keys, then decide about BRLTTY.
7. **Settings search and voice profiles**, when there is time and users are asking.

Steps 1 to 4 are two to three weeks and they change how the product feels more than any feature would. Step 6 is two to three months and it changes who can use it at all.
