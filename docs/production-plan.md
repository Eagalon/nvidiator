# Production plan

What it would take to move Nvidiator from "works on the author's phone" to something a stranger
can install and rely on. Derived from [analysis.md](analysis.md): every item below traces back to
a finding there, and the ordering follows the same logic, most damage first.

This is a plan, not a promise. Nothing here is done unless the analysis says so.

## What "production" means for this app

Four things, none of which are code volume:

1. **It never leaves someone silent.** A screen reader that stops talking is not a degraded app,
   it is a person locked out of their phone. Every failure path has to end in a voice.
2. **A stranger can install it and get what the README promises.** Signed, versioned, one
   download, no adb, no keystore knowledge.
3. **Its failures are visible to its author.** Today a crash on someone else's phone is a
   support message at best. Production means logs arrive without asking.
4. **It is not a liability to its upstreams.** NVDA's licence, eSpeak's licence and the add-on
   authors' notices are all respected, and that is written down where a distributor can find it.

## Phase 0: the four fixes already on dev

These are the ones that would hurt someone using it daily. All four are on `dev` with tests;
none is verified on a device yet.

- Role and state wording (`utils/displayString.py`). Verified: the Python suite goes green.
- A dead TTS engine is restarted once and then announced, instead of silence.
- Nothing installs from `/sdcard/NVDA/addons` without the user saying yes.
- Add-on scripts run off the UI thread, so a looping add-on cannot wedge the reader.

**Done when:** each has been exercised on a real phone, including the two failure cases (kill
the speech engine while it speaks; bind a gesture to a script with an infinite loop).

## Phase 1: a stranger can install it

The workflow on `dev` builds and uploads APKs on every push, and can publish a pre-release by
hand. Before the first real release:

- **Keystore.** Add `ANDROID_KEYSTORE_BASE64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`
  and `ANDROID_KEY_PASSWORD` as repository secrets. Until then every artifact is debug-signed
  and the workflow refuses to publish it, which is the right default.
- **An F-Droid route.** F-Droid is the honest distribution channel for a GPL screen reader: it
  builds from source, so the eSpeak build script and the pinned tag are the whole story, and
  users get updates without the author cutting releases. It needs a metadata file, a
  reproducible build, and no prebuilt binaries in the repo, which is already true.
- **A version policy.** `versionCode` is 74 and `versionName` is 7.4, maintained by hand. Decide
  whether the release workflow derives them, and write it down.

**Done when:** someone who has never heard of adb can install a signed build, and the next
version reaches them without a manual step by the author.

## Phase 2: it never leaves someone silent

The recovery ladder is the best engineering in this app, and two of its three voices were
missing from the tree until the eSpeak build went in. With that fixed, close the remaining gaps:

- **The 15-second safety net** turns the reader off if no engine starts, with an error sound and
  no explanation. Give it one spoken sentence first.
- **The watchdog cannot see a main-thread stall.** Add the second signal the analysis describes:
  the age of the oldest in-flight call *from the main thread*, which a Python loop cannot fake.
- **Direct Boot on a clean build.** With eSpeak data present this should work; verify it on a
  locked phone, because it is the one path where the phone is talking before any user data is
  readable.
- **A device matrix.** It works on one phone. Pick five that cover Android 7, 10, 12, 14 and a
  Chinese OEM ROM, and make "does it speak" the first check on each.

**Done when:** every failure mode in the analysis has a spoken outcome and a way back, and it has
been shown on more than one device.

## Phase 3: failures reach the author

There is a log viewer, `Tools > View log`, and nothing else. A crash on a stranger's phone is
invisible.

- **Crash and ANR capture.** An uncaught-exception handler that writes to the app's files
  directory, and a "send the log" button that shares it. No analytics service: this is a screen
  reader with an accessibility service and all files access, and a third-party SDK in it would
  be a worse trade than the visibility is worth.
- **A health report a user can send.** The health scanner already knows which add-ons failed and
  why. Make its output shareable in one tap.
- **Say what the build is.** A build hash and the eSpeak version in About, so a bug report names
  the thing it came from.

**Done when:** a user with a broken reader can send one file that explains it.

## Phase 4: the add-on boundary

The analysis calls this the security item. The folder confirmation closes the easy path; the
rest is structural.

- **Per-add-on disclosure.** The install dialog reads a `[permissions]` section the add-on writes
  itself, so it is empty for every package that does not volunteer one. Replace it with what the
  app can actually observe: which stand-ins the add-on touched, whether it opens a socket,
  whether it reads the clipboard. `compat._note()` already collects the first of those; the
  store's `unsupportedFor()` is meant to surface it and currently does not.
- **A first-run warning** that add-ons are arbitrary Python with the reader's own access, said
  once, in plain words.
- **A kill switch that works when Python does not.** Recovery already removes an add-on on disk;
  make sure the same is reachable from the notification and from a keyboard shortcut.

**Done when:** a user who installs a hostile add-on finds out before it runs, not after.

## Phase 5: the long tail from the analysis

Ordered by what a user would notice, not by what is easy:

1. The app's own chrome is English only: 341 strings against 28 routed through NVDA's catalogue.
   A screen reader that speaks German in the menus and English in Settings is a strange object.
2. Three test files print FAIL and exit 0, hiding eight real failures. One line each.
3. `library.json` offers three bundles that are not in the tree.
4. The remaining 21 test files need bundles from a build machine. Either commit the fixtures or
   delete the files; a suite nobody can run is worse than a small one that runs.
5. Attribution for the 21 bundled add-ons: one declares a licence, four carry copyright headers,
   none ships a licence file. A `licenses/` directory closes it.

## What is deliberately not planned

- **Multi-track recording, DAW features, anything from the composer side.** Not this project.
- **Windows API completeness.** The compatibility layer's job is to let add-ons load and do the
  parts that make sense on a phone, not to be Wine. The `winVersion` and `buildVersion` lies are
  the right call; the fix is to surface what an add-on actually used, not to stop pretending.
- **A rewrite in Kotlin.** The 5,101-line service is the debt, but a rewrite of a working screen
  reader is how projects die. Split it by responsibility, one extraction at a time, with the
  test suite as the guard.
