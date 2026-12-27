# Nvidiator: a step-by-step plan to production grade

## The bar

"Production grade" for this app means six things, each measurable. Everything below is in service of these, and a step that trades one away is the wrong step.

1. **It says the right thing.** Every role, state, punctuation mark, character description, number and message matches what NVDA says, in every shipped language, and a machine checks it on every commit. Today it does not: 9 assertions in `tests/test_bridge.py` fail on role and state wording.
2. **It is never silent.** A phone that was speaking is still speaking 5 seconds later, or the user has been told, in words, what happened and what to do. Today a dead TTS engine means permanent silence with no explanation (`Speech.java` sets `failed` only inside `OnInitListener`).
3. **It recovers without sight.** Every failure state has a route back that a blind person can walk alone, or the release notes say plainly that this one needs help. Today the main-thread hang in 1.4 of the analysis has no route at all.
4. **Nothing installs itself.** No code reaches the process without the user's explicit, informed yes. Today `/sdcard/NVDA/addons` is polled every 4 seconds and installs whatever appears (`scanInbox`, `NvidiatorService.java:4224`).
5. **A build is reproducible and a release is deliberate.** A clean clone plus CI produces the same APKs; nothing publishes without a human; a bad release can be withdrawn in ten minutes. Today there is no CI, no release build type, no signing config, and the build is missing two required assets.
6. **Someone else can maintain it.** The NVDA pin, the file divergences and the add-on API surface are recorded and checked, so the next NVDA release does not silently break it. Today 5,101 lines in one file and no record of which NVDA files were changed and why.

Two of these are weeks of work each (1 and 2), one is a refactor (6), and the rest are days. The honest total is at the end.

## Sizes

- **S**: 4 hours or less.
- **M**: one to three evenings, 4 to 12 hours.
- **L**: one to two weeks of evenings, 12 to 30 hours.
- **XL**: more than 30 hours, spread over weeks.

Sizes are for one person who knows this codebase, which he does. They include the test for the step, because a step without a test is not done.

---

## Changes in this version

Two decisions from him and one study changed this document. What moved:

- **Play is deferred, not dropped.** It matters to him, but GitHub releases is the channel for now. D5 is now a deferred decision with a trigger, Phase 7 leads with GitHub and F-Droid, 7.2 is written as the cost of Play when it comes back into scope, and the order-of-work sections no longer put Play on the critical path.
- **The YouTube auto-clicker stays, on by default.** His reasoning is right and the plan now says so: it is an accessibility feature for blind users, not a default nobody asked for. D2 and 4.4 now propose keeping it and making it honest, with the Play review risk recorded as something that bites when Play comes back.
- **A study of TalkBack and its forks** (`talkback-forks-study.md`, delivered with this document) changed four steps: 2.11 is new (measure the speech path before optimising it), 3.1 now proposes engine failover rather than only a restart ladder, 3.13 and 3.14 are new (low-latency audio, speech cache and prepared items), and 5.8 is rewritten because the braille modules in the repo are 179 lines of stubs, not NVDA's implementation, which makes braille a bigger job than this document first implied.
- **Phase 3's cost** rose by the two new steps; Phase 7's did not change, it changed shape.
- **Updates and reporting are in the app now** (0.12's sibling): four update channels decided by
  the installed version, with the scheme written down in `update-channels.md`, and Report a bug /
  Send feedback filing to the project's tracker bot. 0.12 still holds: a rebuild is build
  metadata, not a new version, and the label follows it.
- **A person can follow their own report from inside the app.** The app registers the installation
  once, files reports with that phone's own token, and reads back its tickets - status, thread, and
  a reply box while the ticket is open. The token is what makes a ticket this phone's, and it is
  also what closes the forged-report hole the shared key left open: see `my-reports.md` and the
  tracker's `docs/device-api.md`, which is the contract.

---

## Phase 0: a baseline you can trust

Nothing else can be verified until a clean clone builds and the test suite means something. This phase is short and it unblocks everything.

### 0.1 Land the five changes already in flight
The wording fix, TTS restart and failure announcement, the install confirmation, add-on gestures off the main thread, and the CI workflow with espeak-ng built from source for both ABIs.

**Done when:** `dev` builds from a clean clone in CI, both ABIs, and the workflow's build job is green on push and on PR. The publish job exists and can only run by hand.
**Size:** already in flight. Budget half a day to review and land it.
**Status:** met on `dev`. CI builds both ABIs from a clean clone, the build job is green on push to `dev` and on pull requests, and the publish job runs only by hand, always as a pre-release and never as the latest release. The eSpeak build is cached between runs. The APK is debug-signed until a keystore secret exists.

### 0.2 Make the suite honest about failure
Three files print `FAIL` and exit 0: `test_menu_placement` (2 fails), `test_v21` (2), `test_v22_enums_behaviors` (4). A CI wired to exit codes calls 12 files green while 8 assertions fail. Give every file the same `sys.exit(1 if fails else 0)` tail that `test_bridge.py` has, and add a check that no test file can exit 0 with a nonzero fail count.

**Done when:** deliberately breaking one assertion in each of the 31 files turns CI red. That is the test of the test suite.
**Size:** S.

### 0.3 Run the tests on the Python the phone runs
The tests run on 3.11 because NVDA's code needs `StrEnum`; the app runs Python 3.13 under Chaquopy, with 3.11 used only to compile bytecode at build time. Nothing currently runs the suite on 3.13, which is the interpreter that will actually execute this code.

**Done when:** CI runs the suite on both 3.11 and 3.13, and 3.13 is the gate. Any failure that only appears on 3.13 is fixed or documented as a known difference.
**Size:** S to wire, M to fix what it finds.

### 0.4 Replace the machine-local fixtures
11 test files need `/tmp/targets/*.nvda-addon`, bundles that exist only on his machine. Check in small fixture bundles under `tests/fixtures/`, built from source in this repo so no third-party code enters the test path. Keep the real bundles as an optional "fleet" run.

**Done when:** all 31 files run from a clean clone with no `/tmp` setup. The 11 that need a device-only bundle are marked, not skipped silently.
**Size:** M.

### 0.5 Fix the phantom library entries and the missing eSpeak assertion
`library.json` has 23 entries, 20 bundles on disk. `navSounds`, `phoneticPunctuation` and `clock` do not exist, which is why `test_v30_upgrades` and `test_v35_deep` (96 assertions between them) die at line ~120. Either add the bundles or drop the entries and regenerate. Separately, assert that `assets/espeak-ng-data.zip` exists and that `espeakBridge.selfTest` passes, so a missing data file is a red test rather than a silent fallback to the phone's engine.

**Done when:** `library.json` matches disk exactly, and a build with the eSpeak zip removed fails a test rather than shipping a mute core mode.
**Size:** S.
**Status:** the library half is done. The three entries are gone, the bundles were not added (redistributing other authors' add-ons is not our call, which is the reporter's reasoning too), and `tests/test_addon_library.py` fails the build if the list and the folder drift apart again. The eSpeak half is done in the workflow, which checks the voice data and both libraries before the APK is made; it is a workflow step rather than a test, and `espeakBridge.selfTest` is still not asserted.

### 0.6 Turn lint on
`build.gradle` sets `abortOnError = false` and `checkReleaseBuilds = false`, so the release build is never examined. Turn error-level lint on with a baseline file for the existing warnings, and checkReleaseBuilds true.

**Done when:** a new lint error fails CI, and the baseline is small enough that someone reads it once.
**Size:** M, most of it triaging the first run.

### 0.7 A release build type that exists
There is no `buildTypes` block. Release output today is unsigned and unminified. Add a `release` type with a signing config from environment or `local.properties`, `debuggable false`, and either R8 off (Chaquopy and reflection make it risky) or R8 with keep rules and a device test that proves add-ons still load.

**Done when:** `./gradlew assembleRelease` produces an APK that installs and speaks on a device, and the same command in CI produces the same thing.
**Size:** M.

### 0.8 Name the devices
Write down the hardware this is expected to work on: his phone, one slow or old device (2 GB RAM, Android 8 or 9, since minSdk is 24), and an emulator for CI. Record Android version, ABI and whether it is encrypted by default.

**Done when:** `docs/devices.md` exists and the first install works on all three.
**Size:** S.

**Phase 0 total: 3 to 5 days.**

---

### 0.9 Input gestures that behave like NVDA
Touch gestures were rebindable and keyboard commands were not; a gesture that already ran a command could be taken over without a word, leaving the other command silently unbound; a command could not be reset on its own; and sixty-odd commands came in one flat list that cannot be walked by ear.

**Done when:** commands are grouped by what they do; a command can be reset alone or all at once; a conflict names the command it would displace and the user chooses; a command left with nothing says "unbound" instead of disappearing; keys are rebound in the same screen with the same rules; a gesture the phone cannot send is never offered, counted or accepted; and the NVDA menu always keeps a way in across both kinds of binding.
**Status:** done on `dev`. `tests/test_gestures.py` checks the shape and `tests/java` checks the rules on a plain JVM (reset in both directions, conflict arithmetic, the menu check at each API level). Not run on a device.

**Six commands that were not in the list, 24 December 2026.** The service ran object navigation in its four directions (the numpad and NVDA+shift+arrow keys), focus mode (NVDA+space) and gaming mode, but none of the six was in the table Input gestures walks, so no touch gesture could be given to any of them and a phone with no keyboard could not reach focus mode at all. They are listed now: the four object moves under navigation, focus mode under reading because it changes how the page is read rather than where the navigator is, gaming mode under system. The four object moves get NVDA's own numpad wording, because their existing label described the touch command that follows the touch mode.
**Size:** S.

### 0.10 Install beside the original author's build
Both builds used `com.irondonkey.nvidiator`, so installing one replaced the other: with the same
applicationId and, at 0.2.1, the same versionCode, they collided outright. The original author
reported it, and it is his first piece of feedback.

**Done when:** this fork has its own applicationId, the namespace is untouched so every Java package
line and the Python side's import keep working, nothing else assumes the package name (task
affinities, provider authorities, the accessibility service label, user-visible strings), and the
APK, artifact and release names say which build they are.
**Status:** done on `dev`. A `sidebyside` product flavour with applicationId
`com.irondonkey.nvidiator.sidebyside`; affinities use `${applicationId}`; the TalkBack switch text
takes the package as an argument so the adb line always names the installed one; the artifact is
`nvidiator-apks-sidebyside`. `tests/test_package_name.py` fails 11 checks on the old tree.
**Size:** S.

### 0.11 One menu, and a menu gesture that works
The original author's second piece of feedback: on some phones the menu does not open, and a second
menu was added instead of fixing it. Both were true here. The root causes and the fix are written
up in `nvidiator-75-comparison.md`; in short, the menu was an activity started from a service, which
Android 10 and several phone makers block without an error, the fallback was a different and shorter
menu, and two of the three default menu gestures do not exist below Android 11.

**Done when:** there is one menu definition with two hosts, the service draws it over other apps
without starting an activity, the fallback list is gone, gestures the phone cannot send are not
offered, counted or accepted, and every feature that lived only in the fallback list is reachable
somewhere else.
**Status:** done on `dev`, taking the original author's `NvdaMenu` from 7.5. Scan for problems,
which lived only in the fallback list, is now an entry on the menu's Tools page and a bindable
`healthScan` command. `tests/test_menu.py` fails 19 checks on the old tree, and `tests/java` covers
the API levels.
**Size:** M.

### 0.12 Build metadata instead of a version bump
A rebuild is not a new version. `versionName` carries semver build metadata (`0.2.1+build.2`) and
`versionCode` increments, so the build installs as an upgrade without pretending to be a new
release. Anything that parses the version has to cope with the `+`.

**Done when:** the app's own version label follows `versionName`, the CI check that compares them
still passes, and the release notes say plainly that the previous build must be uninstalled first
because the package name changed.
**Status:** done on `dev`. `versionName` "0.2.1+build.2", `versionCode` 76, label "0.2.1 build 2
pre-release"; the CI check strips at the first `+` or `-` before comparing, which it did not before.
The notes are `docs/release-notes/v0.2.1+build.2.md`. Nothing is published.
**Size:** S.

### 0.13 Touch, tablet Settings and web pages on a real tablet
Reported from a Galaxy Tab S10+ on Android 17: touch dead, Settings categories without names, and web
pages that skip text. Four causes. The TalkBack switch turned off the first installed service with
"talkback" in its name, which is Select to Speak where Google's suite is installed. TalkBack takes
gesture detection from Android and Android does not take it back when TalkBack goes off. A row's state
was used as its name. Focusable parts of a web page swallowed the text inside them.

**Done when:** after TalkBack was turned off with Nvidiator on, touch, swipes and double tap work;
every category in two-pane Settings says its title, and swipes go from one pane to the other; a page
in Chrome and in Firefox is read item by item, with field labels, by touch and by keyboard.
**Status:** done on `dev`. `tests/java` covers the switch, naming, pane order and browse keys, and
`tests/test_bridge.py` covers field labels. Taking gesture detection back needs a device: its test
would turn TalkBack on and off and check that a touch moves the navigator. A touch also silences the last
item at once: on the same tablet, stopping the engine only when the next item was ready added about
190 ms to every touch and swipe made while it was still speaking.
Swipes were slower than touch for three reasons: the screen's items were listed after the swipe, and
the focus request and the audio focus request both came before the speech. The items are now listed
while the finger moves, and both requests follow the speech.
Firefox names web roles in its own words, which nothing read, so its links, images and landmarks had
no role and a named section hid the text inside it. `WebRole` translates them once.
Chrome on this tablet lists only the part of a page that is on the screen, so swipes, letter keys and
say all ended at its bottom edge. A swipe there now scrolls the page and goes on, also when a bar fixed
to the screen comes next. Letter keys that find nothing on the screen ask the browser to search the
rest of the page. Parts of a page above or below the window are skipped with everything in them:
listing a long article took seconds. A page that loads more as it scrolls had no stopping point:
say all scrolled and read on for ever, and nothing said it would stop (issue #21). It now stops
after 500 items, the number of lines the speech history keeps, so a reading cannot outlive the
record of what it said, and it says so when it stops there.
Firefox reports a live message from the text inside the live region, so its ancestors are searched for
the live setting. It also reports any changed text as if it was typed, which is ignored outside a
field. It does not report the chosen value of a closed drop-down, so only the label is read.
These need a device. A test would open a page of 60 paragraphs between two headings in each browser,
and one with bars fixed to the top and bottom, and check that swipes, H, Shift+H and say all reach the
last paragraph and come back, that a status message is spoken when a button changes it, and that a
button that renames itself says its new name once.
**The emulator job hung, and now cannot.** On 26 December 2026 four runs in a row entered the
emulator step and never left it, two on dev, one on main and one release run, each cancelled by
hand after 20 to 70 minutes. The cause was in the checks, not in the emulator: the log of the first
ends on "Installing the Navigation Sound Effects add-on from the app's own library." and says
nothing for the next fifty-five minutes. Every check drove the device through `adb` with no
timeout anywhere, so an `adb shell am start -W` that never returned - or any call against an
emulator that had died - waited for ever, and the job had no way to tell that from slow work. The
emulator itself was never the problem: it boots in about ten seconds on the hosted runner, headless,
with KVM, and `sys.boot_completed` arrives. `tools/emulator-run-checks.sh` now runs every check
under its own limit and puts every adb call through a shim that kills it after 90 seconds, prints
what the machine looked like, and marks the check as having lost adb so it cannot pass. A check
that hangs costs its limit and names itself; the job has a 60 minute backstop above that. Proved by
`tests/test_emulator_runner.py`, which drives the runner with a fake adb and stub checks.

A second lesson from the same checks: the emulator is part of the measurement. The `google_apis`
image carries a speech engine but leaves `tts_default_synth` unset, so the app's own fifteen-second
no-speech guard turned the reader's service off partway through a check, and the failure read as the
app dropping its service. `tools/emulator-voice.sh` now sets the default engine by the package the
image has and reads it back, so a check that still fails with a voice is a result about the app.

**Size:** M.

### 0.14 Split tap
Reported from a tablet on Android 17: one finger on an item and a tap with another did nothing.
Android's own second-finger tap only works with both fingers almost in the same place, and after a
second finger it reports nothing until every finger has lifted. So on Android 13 and newer the reader
takes the fingers from `TouchInteractionController`, and `Fingers` works out every gesture from them.
A switch in the touch settings, and older Android, leave the gestures to Android.
**Done when:** resting on a button and tapping once or twice with another finger presses it once, again
and again without lifting the first finger, and every other touch gesture still works.
**Status:** done. `tests/java` plays fingers into `Fingers` for each gesture. Handing the fingers over
needs a device: its test would rest one finger on a counting button, tap with another, slide to a second
button, tap again, and check both counts; then a scroll, and a key of the on-screen keyboard, which has
to type once. Shipped with the switch **off** in build 9: the finger path is gated on the setting, on
shutdown and on another reader, but not on game-quiet or sleep mode, so a single-finger tap in an app
Nvidiator has stepped back from may not pass through, and a person who cannot navigate cannot reach the
setting to turn it off. Since then the fingers go back to Android while a sleeping app or a game is on
the screen. That needs a device too: its test would put an app with a counting button to sleep, tap the
button once, and check that it counted, then wake the app and split tap the button.
**Size:** M.

### 0.15 Buttons without a name
Reported from Plex: its "Can't Reach Server" screen could not be left. Its Retry and Close buttons hide
their text from screen readers, and a button without a name was skipped by swipes and by touch.
**Done when:** a button that has no name but has an id is reached, and says the words in its id.
**Status:** done. `tests/java` covers the words. Reaching the button needs a device: its test would show
two clickable views without text, one with an id, and swipe to it.
**Size:** S.
**Size:** S.

### 0.16 A pull request from a fork can be green
Every contributor's pull request ran red, and none of it was their fault. GitHub does not give a
fork's pull request the repository's secrets, `NVDA_INGEST_KEY` is one of them, the APK step passed
`-PrequireIngest` whether or not the key was there, and `verifyIngest` throws when it is empty. The
build now decides once whether the run has the key. With it, the build requires it, as before. On a
pull request without it, the build runs without it and every check that does not need it still runs.
A push or a dispatch of this repository without the key still fails on purpose, and the publish job
now refuses an APK built without it, so the release path is stricter than it was rather than looser.
**Done when:** a pull request from a fork is green on everything except the one thing a fork cannot
have, a run of this repository without the secret fails, and a release cannot be published from a
build that could not report.
**Status:** done. `tests/test_fork_pull_requests.py` runs the decision step under `sh` with the key
present, absent on a pull request, and absent on a push, and checks that no gradle line names
`-PrequireIngest` itself and that the publish job refuses on the build job's output. It fails six
ways on the workflow before this change. `CONTRIBUTING.md` says what a contributor sees and what
green means. Not verified end to end: no pull request from a fork has run on the new workflow yet,
and the first one to run is the proof. A pull request from a branch of this repository is not that
test, because it does receive the secret.
**Size:** S.

### 0.17 A patch on a build is named as one
He asked for the next release to be called build 9 patch 2, which the version scheme could not say.
The build number in `versionName` is the only part the update check compares, so a version of
`0.2.1+build.9.2` reads as build 9 in the comparison carried inside a phone on build 9: it would have
been offered to build 8 and withheld from the people the patch is for. The release is therefore
`0.2.1+build.10` with the label "0.2.1 build 9 patch 2", and the walkthrough gate now compares
`docs/getting-started.md` against the label the app announces rather than against a name derived from
`versionName`. `docs/update-channels.md` records the rule.
**Done when:** the app announces "0.2.1 build 9 patch 2", a phone on build 9 is offered the release,
the tag is `v0.2.1+build.10`, and the walkthrough gate passes on the page that names the label.
**Status:** done. `tests/test_walkthrough.py` covers the label being the thing compared: a page naming
the label passes, a label that does not match the page fails, and the publish job passes the label to
the gate. Not verified on a phone: that the About screen shows the label as written, which the string
itself is the whole of.
**Size:** S.

### 0.18 Updates by patch, not a full download
He asked whether an update could download only what changed, because 120 MB per update is a lot of
data for people on limited plans. Measured first, on the real pair: build 9 to build 9 patch 2 has 300
of 308 zip entries identical, 80 MB of the 120 MB untouched, and a patch of 12.2 MB, a tenth of the
APK. The release step builds one patch per ABI and publishes it with a manifest; the app picks the
patch whose base is the build installed, applies it to its own APK, and installs the result only after
the length, the patch's sha256, the manifest's sha256 and the signing certificate all agree. Anything
else is the full download.
**Done when:** a phone on the previous build updates from a patch of about a tenth of the APK, and any
doubt at all - no patch, another base, a damaged patch, a different signature - ends in the full
download and never in an install.
**Status:** done on `dev`. `tests/test_patch.py` builds a patch, applies it, and proves the refusals: a
patch for another base, a damaged patch, a truncated patch, a rebuilt file that does not match the
manifest, and the app answering "fall back" rather than raising for each. Measured on the real APKs:
12,184,737 bytes for the arm64 pair, built in 6.4 s, applied in 0.3 s to a file whose sha256 is the
published APK's. Not verified on a phone: the apply and the installer hand-off need a device, and the
first patch cannot be used until releases share a signing key, because today every build is debug-
signed with a fresh key and an update has to uninstall first.
**Size:** M.

### 0.19 An About screen that says where the app lives
He asked for an About section with the information about the app, a button to the GitHub releases
page, a button to join the Telegram channel, and the other useful things beside them. The screen
already existed - version, attribution, the update channel, the update check, and the licence and
what's new behind the NVDA menu - but it named the source as a URL inside a paragraph and gave no way
to reach the releases or the channel at all, which for a person using a screen reader means retyping
an address they cannot check by looking at it.
**Done when:** the About screen has a named button for the releases page, the Telegram channel and the
source; every address is https on a host the app means; opening one says where it is going before the
app is left; an address that opens nothing is read out and can be copied; and the screen states what
the channel's signing key costs.
**Status:** done on `dev`. `tests/test_about.py` pins the three addresses and the shape of the
screen; `tests/java` covers the host rule, including plain http, a lookalike host, and an address that
hides another site after an `@`. Not verified on a phone: that a tap opens the browser, that the
address is spoken first, and that the copy fallback appears when nothing answers.
**Size:** S.

## Phase 1: make the tests a test suite

Phase 0 makes the suite honest. This phase makes it capable, because speech correctness and reliability both need machinery that does not exist: a way to capture what the app says, a way to drive the Java half, and a way to run the whole thing in CI.

### 1.1 Migrate to pytest with markers
31 plain scripts, no runner, no fixtures, 493 assertions that mostly pass. Convert to pytest with three markers: `desktop` (no device, no network), `device` (instrumented, needs an emulator or phone), `network` (hits the add-on store). Keep the assertions themselves unchanged so the migration can be verified by comparing pass counts.

**Done when:** `pytest -m desktop` runs every assertion the 31 scripts ran, with the same count, and a single failing assertion names the file, line and the spoken string it expected.
**Size:** L.

### 1.2 Structured results
One assertion helper that emits JUnit XML and a JSON record per case: input node, expected phrase, actual phrase, locale. This is what makes a speech regression readable in a CI diff instead of a wall of `FAIL` lines.

**Done when:** a CI run uploads a machine-readable speech report as an artifact.
**Size:** M.

### 1.3 JVM tests for the Java half
The analysis found zero Java coverage, and 1.2, 1.3, 1.4 and 1.5 all live in Java. Robolectric can cover the pure logic: `Nodes.toJson` field mapping, `GestureMap` resolution, `Prefs` defaults and the Direct Boot in-memory fallback, the watchdog's arithmetic (`watchdogLoop`, line 4382), the install decision path, and `Speech`'s state machine against a shadow `TextToSpeech`.

**Done when:** `./gradlew test` runs in CI and covers the watchdog timing, the install gate and the speech ladder.
**Size:** L.

### 1.4 Instrumented tests, and a fake TTS engine
The key piece: a tiny test TTS engine APK that implements `TextToSpeechService`, writes every utterance it is asked to speak to a file with a timestamp, and can be told to fail on demand. That turns "does it say the right thing" and "what happens when the engine dies" into assertions. Then instrumented tests for: service connects and speaks, Direct Boot path, the install dialog, `RecoveryActivity`, core mode.

**Done when:** `connectedAndroidTest` runs on an x86_64 emulator in CI and the fake engine's transcript is an artifact.
**Size:** XL. This is the single highest-value piece of infrastructure in the plan.

### 1.5 A speech capture harness
One command that installs the build on a device, runs a scripted walkthrough (open Settings, focus each control, type into a field, scroll a list), and produces a transcript of every utterance with the node JSON that produced it. This is the tool that makes Phase 2 and every future release reviewable in minutes rather than by ear.

**Done when:** the walkthrough runs unattended and the transcript diffs against the previous run.
**Size:** M once 1.4 exists.

### 1.6 A device story for CI
Emulators have no real TTS, no Bluetooth, no encrypted storage, no real Direct Boot, and no accessibility service worth the name. Options: one physical arm64 phone as a self-hosted runner, or a documented manual device gate for every release candidate. The second is cheaper and acceptable if the gate is real.

**Done when:** the choice is recorded and the manual gate is a checklist in the repo, not a memory.
**Size:** S to decide, M to set up a self-hosted runner.

**Phase 1 total: 2 to 3 weeks.**

---

## Phase 2: speech correctness

This is the product. Everything else in the plan is about not losing it.

### 2.1 Restore the `displayString` contract, properly
The in-flight fix makes the label lookup work. Do the whole contract: `displayString`, `formatFields` and `isCurrent` all read `_displayStringLabels`, with `name.replace("_", " ").lower()` as the fallback so an unlabelled role still says something. Then prove it against NVDA's own tables rather than a handful of examples.

**Done when:** a test iterates all 156 entries in `controlTypes/role.py`'s `_roleLabels` and all 51 in `state.py`'s `_stateLabels`, in all 73 shipped locales, asserting `displayString` equals the table's value wherever the table has one, and fails if any value equals the mechanical fallback where NVDA differs. That test cannot be passed by a stub.
**Size:** M.

### 2.2 Record which NVDA files are ours, adapted, or replaced
231 Python files, 78 carrying NV Access headers. Diff all 78 against the pinned NVDA release and write `tools/nvda_file_map.json`: path, upstream blob hash, classification (`unmodified`, `adapted`, `replaced`), and a one-line reason for anything not unmodified. `utils/displayString.py` is the only `replaced` file today, and it is exactly how 1.1 happened.

**Done when:** CI fails if a mapped file's hash changes without the map changing, and fails if a file classified `replaced` has no reason.
**Size:** M. This is also the anti-drift mechanism for Phase 10.

### 2.3 A golden corpus
Node JSON in, expected phrase out, per locale, checked into `tests/speech/`. Start at about 200 cases: the top 40 Android widget classes, checked/unchecked/disabled/selected, headings and levels, landmarks, lists and positions, tables, progress, editable with and without hint, password, popup, expanded/collapsed, visited links, live regions, and the empty-name cases that produce "button" alone.

**Done when:** the corpus runs in CI, diffs are phrase-level, and a human has reviewed every expected value once. After that, a diff is a decision, not an accident.
**Size:** L.

### 2.4 A language matrix with human sign-off
Run the corpus in the twelve languages that matter most for his audience and for testing translation mechanics (English, German, French, Spanish, Portuguese-BR, Russian, Polish, Arabic, Hindi, Bengali, Chinese Simplified, Japanese), and have a native speaker confirm 20 phrases each. German alone would have caught 1.1.

**Done when:** `tests/speech/signoff.md` records who confirmed which language and when.
**Size:** M per language, mostly waiting on people.

### 2.5 Punctuation and symbols
`symbols.dic` per locale, all four levels (none, some, most, all), code and math content at "most" and "all", custom symbol dictionaries from add-ons, and the interaction with speech dictionaries. Note the measured asymmetry: 73 locale directories, 61 with `symbols.dic`, 67 with `characterDescriptions.dic`, 62 with a compiled `nvda.mo`. 16 locales are incomplete in some way. Decide and test the fallback for each.

**Done when:** per-level, per-language tests exist and a device listen-through at each level matches.
**Size:** M.

### 2.6 Character descriptions, spelling and capitals
NVDA's `characterDescriptions.dic`, the spelling commands, delayed character descriptions, `sayCap`, `beepCaps` and `capPitch`. German and Chinese differ most here, which is why they are the test languages.

**Done when:** spelling a word with mixed case and punctuation in German and in Chinese produces what NVDA produces, verified by a speaker.
**Size:** M.

**Typed capitals, 24 December 2026.** The typed-character echo asked the Python side for NVDA's spelling wording, which is "cap A", and `Speech.speakCharacter` then added the "Say cap before capitals" prefix on top of it: with the setting on a typed capital was spoken as "cap cap A", and with it off the setting did nothing and every capital was still spoken with "cap". The echo now asks for the character without that word (`NvdaPy.spokenCharacter`), so the setting decides it once; spelling and reading the character at the caret keep NVDA's wording. What a phone says is unverified: that needs a device and an ear.

### 2.7 Numbers, dates, times, currency, units
Android formats these with the phone's locale; NVDA formats them with its own rules. Where they disagree (digit grouping, decimal separators, 12/24 hour, RTL numerals), that is a decision, not an accident.

**Done when:** corpus cases exist per locale and each disagreement is either fixed or recorded with a reason.
**Size:** M.

### 2.8 Speech composition
The rules that make an announcement sound like NVDA rather than like a list: name, role, state, position, description ordering; dedup when the name and the description match; "clickable", "visited", "has popup", "2 of 7", table coordinates, nesting depth; suppression when focus moves but nothing changed; progress bar cadence.

**Done when:** a device walkthrough of Settings, Messages, Phone, Chrome and YouTube produces announcements he would accept as NVDA's, recorded in the corpus.
**Size:** L.

**A slider's value through the add-on API, 24 December 2026.** `androidApi._nodeToProps` reads a node for `api.getFocusObject()` and the Python console, and it put a range in under the key `value` while `androidRoles._rangeValue` reads `cur`. The number was therefore dropped and a slider came back as "Volume slider" with no value; a state description ("40 percent") was not read at all. Both now go in under the keys the speech reads, so the object an add-on sees says what the reader says.
**A check box's state, 25 December 2026.** Every toggle on the Settings screen put its state into its own description as well as leaving it on the check box ("Play sounds, checked"), so the state was spoken twice: the reader said "Play sounds, checked, check box, checked", and TalkBack reads the description and then the state in the same order. The description is the label alone now and the state comes from the widget, which is what speaks it. `tests/test_own_strings.py` holds the rule. The same description is still written in `WxFormActivity`'s check box, in the add-on settings forms, and is left alone here because issue #9 is being worked on in that screen. What a device says is unverified: that needs a phone and an ear.
**Table coordinates, 24 December 2026.** A list reports "2 of 7" and a table reports "row 2 column 3", and `Nodes.toJson` sent a position only when the collection had one row or one column, which is a list. A real table therefore sent nothing and a cell was announced with no idea where it was. The rule now lives in `CellPosition`, so a cell in a table carries `rowNumber` and `columnNumber`, and `propertiesForNode` hands them to NVDA's own "row %s" and "column %s". Lists are unchanged. The JVM test covers the rule and a Python test covers the words; what a phone announces needs a device.
**A form field in single-letter navigation, 24 December 2026.** Pressing F with nothing to find said "no next unknown": the message names the kind it looked for by NVDA's role, and a form field is not one of NVDA's roles, so it fell through to the role name for UNKNOWN. A form field now has words of its own, in `strings.xml` with the rest of the app's own strings, so the message reads "no next form field".

### 2.9 Keyboard echo and command keys
Typed characters and words, `speakCommandKeys`, input help mode, the NVDA key on Insert and Caps Lock, single-letter navigation.

**Done when:** an instrumented test injects a key stream and asserts the echo, and a hardware keyboard on a device behaves the same.
**Size:** M.

### 2.10 A spoken release gate
A 20-minute scripted listen-through on a real device for every release candidate: 40 items, each pass or fail, recorded. He or a blind tester does it. This is the only check that catches "it says the right words in the wrong order at the wrong moment".

**Done when:** `docs/speech-gate.md` exists and one completed run is attached to each release.
**Size:** S per release.

### 2.11 Measure the speech path
Before optimising anything, find out where the milliseconds go. Named timers for gesture to speech start, `NvdaPy.call` duration for `describe`, TTS first-audio, and end to end, recorded per release. TalkBack has this (`PrimesController`, `LatencyExtension`, `EventLatencyLogger` in `utils/output`); Nvidiator measures nothing, so nobody can say whether the Python call or the engine dominates. The study in `talkback-forks-study.md` argues the engine is 60 to 70 ms and the Python call is single digits, but that is an inference until it is measured.

**Done when:** the four numbers exist for three devices and are in `docs/perf.md`, and the release gate fails if any of them regresses by more than 50 %.
**Size:** S.

**Phase 2 total: 3 to 4 weeks.**

---

## Phase 3: never leave someone without a reader

A bad review is not the failure mode. The failure mode is a person who cannot make a call or turn off an alarm. Every step here is about the interval between "it stopped" and "it works again", and about what the user hears during it.

### 3.1 Engine failover, not just a restart
The in-flight fix restarts a dead engine. Make it failover instead, which is what TalkBack does in `FailoverTextToSpeech` and what SandFly does with a 3-second silence rule: hold the current engine and one fallback, watch `UtteranceProgressListener` and `speak`'s return, and switch engines when one stops answering rather than restarting the same one. Then the ladder: current engine, fallback engine, eSpeak, tones, and a spoken phrase naming what happened at every rung. Cover the cases the fix does not: engine uninstalled mid-session, engine package updated (the system kills and rebinds the service), no engine installed at all, engine lacking the current language, engine that accepts `speak` and never calls `onStart` (a hang, not an error), and audio route changes to Bluetooth.

**Done when:** the fake engine from 1.4 walks the whole ladder in an instrumented test, and a device test with the real engine disabled by `pm disable` produces speech from the fallback engine and then a spoken explanation.
**Size:** L.

### 3.2 Put a deadline on `NvdaPy.call`
Every `describe`, `filterSpeech`, `processSymbols` and `speakCharacter` is a synchronous `bridge.callAttr` on the main thread with no timeout (`NvdaPy.java:186`). Python latency is UI latency; a Python deadlock is a UI deadlock. Give calls a deadline (start at 1.5 s for a describe, 3 s for a heavy one), return a Java-only description when it expires, count the timeout as a missed beat for the watchdog, and keep the existing `rememberFrozen`/`SKIPPABLE` behaviour so a known-heavy job is skipped once rather than freezing twice.

**Done when:** a Python function that sleeps 5 s produces a slower announcement, not a frozen screen, and the watchdog sees it.
**Size:** M.

### 3.3 A watchdog that sees a stuck main thread
The in-flight change moves `Addons.gesture` off the UI thread. The second half of 1.4 is the signal: `inflight` already keys on thread id, so track the age of the oldest in-flight call from the main thread and recover when it exceeds a few seconds. Before escalating, make it audible: a short "please wait" or a tick, so the user knows the reader is alive and working rather than dead.

**Done when:** an add-on with `while True: pass` in a gesture costs the phrase and a spoken notice, and the reader keeps working. Today it costs the phone until force-stop.
**Size:** M.

### 3.4 Crash-loop detection and a safe mode
Count startups that die within 20 seconds. After two, start with add-ons disabled and say so. After four, start in core mode and say so. After six, disable the accessibility service and post a notification with spoken instructions. Store the counter in device-protected storage so it survives the crash it is counting.

**Done when:** a debug hook simulates each tier, the spoken message names what was turned off, and Settings shows the current safe-mode state and a way out.
**Size:** M.

### 3.5 A guard process
When the main process is wedged hard enough that Android shows no dialog, nothing inside that process can help. A small second process (`android:process=":guard"`) can: it binds to the service, watches a heartbeat file, and on a stall force-stops and restarts the main process, speaking through its own minimal TTS while it does. This is the only step in the plan that helps the worst case, and it is also the one with a real cost: a second process, more memory, more battery. Decide whether that trade is worth it. [D1]

**Done when:** killing the main process by hand from the guard's debug menu recovers with speech in under 10 seconds, and a 24-hour soak shows no measurable battery difference.
**Size:** L.

### 3.6 A startup budget
Measure cold start to first utterance: warm, after reboot, Direct Boot before unlock, after an update, and at 5 % battery. Set a budget (suggest 3 s warm, 8 s cold, 12 s Direct Boot) and record the numbers per release. Right now nobody knows what they are.

**Done when:** `docs/perf.md` has the numbers for three devices, and a regression of more than 50 % is treated as a release blocker.
**Size:** M the first time, S per release.

### 3.7 Direct Boot, done properly
`ensureEspeakData` correctly unpacks into device-protected storage (`createDeviceProtectedStorageContext`), which is what makes pre-unlock speech possible. But `Prefs` reads credential-protected `SharedPreferences` and falls back to an in-memory set before the first unlock (`Prefs.java:80`), so before unlock the reader runs on defaults: rate, pitch, volume, language, symbol level and engine choice are all ignored. Move the speech-critical subset into device-protected storage, and test a real encrypted reboot rather than a simulated one.

**Done when:** a phone with file-based encryption, rebooted and not yet unlocked, speaks with the user's own voice settings, and the test that proves it is in the device gate.
**Size:** M.

**Direct-boot speech, 22 December 2026.** The reader spoke at the lock screen only for the first second or two of the service: core mode was left as soon as the Python core came up, and from then on the phone's engine, which cannot start before the unlock, was the only voice. Speech now stays on the bundled voice for as long as the device is locked; the phone's engine is not sent a phrase before its init callback has answered (an engine that is still starting answers ERROR, which the old code read as a dead engine on the first phrase the reader ever spoke), and the phrases that arrive while it starts are held and released in order; a bundled-voice failure is only a verdict when the Python core was up, so a failure before the unlock is retried instead of ruling the voice out for the rest of the session; the boot phrases are spoken on the speech thread rather than the thread that draws the screen; the 15-second self-disable no longer fires before the unlock, where a silent reader is one waiting rather than one that failed; and a start that answers now clears the failure flag that used to skip the greeting, the ducking and the touch exploration after the unlock. The rules are `DirectBootVoice`, tested on the JVM. What a real encrypted reboot does is still unverified.

**Leaving core mode, 24 December 2026.** The other end of the same story was wrong: core mode was left when the core answered only if the phone had been locked at start. On an unlocked phone whose first start ran past the twelve-second check (a large update to unpack, a slow phone) the core then came up and the reader stayed in core mode for the whole session - eSpeak instead of the chosen voice, add-on speech hooks and add-on events off, and Recovery at the top of the NVDA menu - until the user restarted it by hand. A core that answers now leaves core mode whether or not the phone was locked, and a frozen core is the one case that stays, because the watchdog owns that and Recovery reboots it. The rule is `CoreMode`, tested on the JVM; the voice change it restores needs a device to hear.

### 3.8 Memory pressure and process death
`onTrimMemory`, Chaquopy's heap, 20 add-ons loaded on a 2 GB device, and what happens after Android kills the process: does the service come back speaking, or come back silent? Test with `am send-trim-memory` at each level and with the "don't keep activities" developer option.

**Done when:** behaviour at each trim level is documented, the process-death path restarts speech, and a 2 GB device with the bundled add-ons survives an hour of use.
**Size:** M.

### 3.9 Update safety
An in-place upgrade must keep prefs, installed add-ons, the gesture map, the locale and the eSpeak data. A version that changes the Python minor version must clear add-on bytecode caches. A downgrade must not brick. Test the matrix: 7.3 to 7.4 to dev, and dev back to 7.4.

**Done when:** the upgrade matrix runs on a device as part of the release gate, and the downgrade case is either supported or refused with a spoken explanation.
**Size:** M.

### 3.10 Prove recovery, blind
List every route back and test each one with the screen off or with TalkBack in place of Nvidiator: four four-finger swipes up within 3 s, Ctrl+Alt+Shift+Backspace, the guard process if built, force-stop from Settings (needs TalkBack or a sighted helper), the recovery screen, uninstall. `TalkBackSwitch` needs `WRITE_SECURE_SETTINGS`, which only adb grants, so it is not a user route and the code already says so.

**Done when:** `docs/recovery.md` has a table with "works unaided", "needs TalkBack", "needs sighted help" per route, and every "needs sighted help" is either fixed or stated in the release notes and the user guide.
**Size:** M.

### 3.11 The 15-second safety net says something first
If no engine ever starts, `onServiceConnected` plays an error tone and calls `disableSelf()` after 1.5 s. That is better than a dead service holding touch exploration, but it turns the screen reader off on someone who cannot see why. One spoken sentence, through whatever engine will answer, before it does that.

**Done when:** the no-engine case speaks a sentence naming the problem and what to do, in the user's language.
**Size:** S.

### 3.12 A soak
24 hours with the service running, the screen locking and unlocking, Bluetooth connecting and disconnecting, a few add-ons active, and a battery check at the end. Watch the log for growing threads, handles and heap.

**Done when:** no leak, no ANR, no unexplained silence, and battery impact stated as a number.
**Size:** M.

### 3.13 A low-latency audio path
The usual Android audio path costs 60 to 70 ms before speech reaches the speaker; SandFly measures about 21 ms through a single `AudioTrack` at the device's native sample rate with `PERFORMANCE_MODE_LOW_LATENCY`. Nvidiator already owns an `AudioTrack` path for PCM and for its own sounds, so this is closer than it looks. Route synthesised speech and Nvidiator's sounds through one fast track, keep the normal path for engines that play their own audio, and turn it off for calls and microphone use.

**Done when:** the measured gesture-to-audio number from 2.11 improves by at least 30 ms on a device, and speech does not break up on a low-end phone.
**Size:** L.

### 3.14 Speech cache and a prepared next item
TalkBack keeps synthesised speech as audio (`SpeechCacheManager`, `SpeechCacheController`, `AudioTrackSpeechCachePlayer`) so a repeat does not wait for the engine, and both forks prepare the next and previous item while the current one is being read. In Nvidiator that means prefetching `describe` for the next and previous sibling on a background thread while the current item speaks, and caching the synthesis of short, frequent phrases ("check box", "button", "not checked"). Worth 20 to 30 ms per swipe once 2.11 shows the Python call is fast.

**Done when:** swipes on a device reuse a prepared description at least three times in four, and a cache hit plays without an engine call.
**Size:** M.

**Phase 3 total: 5 to 7 weeks.**

---

## Phase 4: the add-on trust boundary

Add-ons are arbitrary Python inside a process holding an accessibility service, All Files access, the clipboard, the microphone and the network. The install confirmation in flight closes the unattended path. This phase makes the boundary honest rather than merely gated.

### 4.1 Confirmation everywhere, with provenance
The in-flight change makes the folder route ask. Add three things: the file's hash shown in the dialog and recorded in the log, the source labelled (store-verified, user-picked, folder drop), and an install log line with path, hash and time for every install, including the ones that are declined.

**Done when:** dropping a replaced bundle with the same name and size prompts again because the hash changed, and the log shows the path it came from.
**Size:** M.

### 4.2 Say what a source means
Three labels, used consistently in the dialog, the add-on list and the store: `verified` (hash matches the NV Access catalogue through `storeClient`), `unverified` (a file the user picked), `unknown` (found in the watched folder). Never present the manifest's `[permissions]` list as a safety signal: it is self-declared, and none of the 21 bundled add-ons declares one, so it is always empty in practice.

**Done when:** the dialog text no longer implies a short list means safe, and `docs/addons.md` states plainly what an add-on can reach.
**Size:** S.

### 4.3 A capability record per add-on
`nvidiator/androidApi.py` exposes 54 functions. Classify the dangerous ones: clipboard read and write, `screenText`, `takeScreenshot`, microphone open/read, `openUrl`/`openPath`, node `performAction` (which can drive other apps), and `setPref` on speech settings. Key a grant record to the bundle hash in `addons/.permissions.json`, and ask once, in words, the first time an add-on uses one. This is not a sandbox and should never be described as one. It is informed consent, which is what the product currently lacks.

**Done when:** an add-on that reads the clipboard without a recorded grant gets a spoken prompt naming the add-on and the capability, and a declined grant makes the call return empty rather than data.
**Size:** L.

### 4.4 The bundled set
21 packages ship with the app, 20 in `addonLibrary` plus `youtubeSkip`, which installs automatically on first run and starts a daemon thread clicking YouTube's skip button every 1.2 s. It stays, on by default: he is right that it is an accessibility feature for blind users rather than a default nobody asked for, and a skip button that is unreachable by touch exploration is exactly the kind of thing a screen reader should solve. What it needs is to be honest about itself: visible in settings with a plain description of what it does and which app it touches, easy to turn off (it already answers to NVDA+shift+y), announced once on first run so nobody discovers it by surprise, and its clicks logged so a user who wonders why YouTube skipped can see why. The Google Play risk stands and is recorded in 7.2: Google's Accessibility API policy prohibits autonomous action, so when Play comes back into scope this is a declaration to write, not a feature to hide. [D2]

**Done when:** the feature is discoverable in settings, described in one sentence a user can understand, switchable off in two gestures, and `docs/addons-audit.md` records for every bundle what it does, whether it touches the network, and what it writes.
**Size:** M.

### 4.5 Make the compat layer's honesty reach the store
`compat._note()` records which Windows stand-ins an add-on touched and `unsupportedFor()` is meant to surface them so the store can mark an add-on `partial`. `tests/test_compat.py` fails both assertions on this today. This is the mitigation for the deliberate lies in `winVersion.getWinVer()` (Windows 11 23H2) and `buildVersion.version` (2025.3): an add-on takes its modern branch and finds stubs, and the user is entitled to know before installing.

**Done when:** both failing assertions pass, and the add-on list shows "uses N Windows features that do nothing here" for an add-on that does.
**Size:** M.

**The standard library the checker judges against, 25 December 2026.** `addonAnalysis` decides what the store may claim about an add-on by testing each import against a frozen list of the phone's standard library, and that list was built from Python 3.11 while `build.gradle` targets 3.13. Every module CPython has removed since was therefore counted as present - `imp`, `distutils`, `asynchat`, `asyncore`, `smtpd`, and the 19 PEP 594 modules (`aifc`, `cgi`, `uu`, `xdrlib`, `telnetlib`, `nntplib` and the rest) - so an add-on importing one was offered as "Works on Android" and then failed to load on the phone. The list is Python 3.13.18's own `sys.stdlib_module_names` now, generated from a real interpreter rather than edited by hand. `tests/test_analysis.py` checks that each removed module is refused and that `json`, `sqlite3`, `re`, `tkinter` and the app's own `audioop` are still offered, and it is in the CI list; it had a stale check that called a synthesizer add-on partial, which the checker stopped doing when synthesizers began to run, and that is corrected in the same commit. Two things it does not model: Chaquopy may prune modules CPython has (`tkinter` and `curses` are the likely ones), which needs the phone's own interpreter to enumerate, and the generated `addonSupport.py` table was built on 23 November with the old list, so it keeps its old verdicts until `tools/build_addon_support.py` runs again on a machine that can reach the store.

### 4.6 Fuzz the unpacker and the analyser
`installBundle` has a correct zip-slip guard (realpath containment). Prove it: hostile archives with `../`, absolute paths, symlinks, duplicate entries, a zip bomb, a 100 MB manifest, and a truncated file. Then the same for `addonAnalysis`.

**Done when:** the fuzz target runs in CI and no input escapes the add-on directory or crashes the installer.
**Size:** M.

### 4.7 Store client hardening
Keep the SHA-256 verification against the catalogue and the HTTPS-only redirect rule; both are good. Add a pinned host allowlist, fail closed on any redirect to a new host, and a signed or hash-pinned catalogue cache so a compromised mirror cannot serve a different list.

**Done when:** a test serves a redirect to an attacker host and the install refuses, with a spoken reason.
**Size:** M.

### 4.8 Isolate add-on execution (optional)
A second process for add-ons with a permission-checked IPC surface would be real isolation. The cost is that every node access becomes IPC, which is most of what an add-on does. Not recommended now; record the reasoning so it is a decision rather than an omission.
**Size:** XL. Optional.

**Phase 4 total: 3 to 4 weeks.**

---

## Phase 5: its own accessibility

The app has to be usable by the people it is for, on first run, without a sighted helper. This is the phase most likely to be skipped and the one that decides whether anyone can actually adopt it.

### 5.1 First run without a reader
Before the service is enabled there is no screen reader. `MainActivity` must speak using the phone's TTS directly, walk the user through enabling the service in Settings step by step, and offer a "read the current screen" fallback for when the user is lost in Settings. Nothing about the first five minutes may require reading.

**Done when:** a blind tester installs the APK and gets to a working reader unaided, on a phone that has never had Nvidiator on it. Do this with two different phones.
**Size:** L.

### 5.2 Audit every screen
394 `R.string` references and 28 `UiText.get` calls across 38 Java files, with custom-built views in `SettingsActivity`, `WxFormActivity`, `InputGesturesActivity`, `AddonStoreActivity` and `RecoveryActivity`. Every interactive control needs a role, a label, a state, and an accessibility action for adjust and activate. Sliders built from `SeekBar` are fine; sliders built from a custom view are not unless they expose `AccessibilityNodeInfo.RangeInfo`.

**Done when:** Espresso `AccessibilityChecks` runs on every activity in CI with no "no label", "small touch target" or "missing state" errors.
**Size:** L.

**The console's history, 25 December 2026.** The Python console keeps its command history between visits, and the position in that history began at 0 for every new screen, so the first Previous (or Up) after opening the console gave the oldest command ever typed rather than the last one - and Enter would have run it. The position now starts at the end of the history. `tests/test_console.py` holds it; the screen itself needs a device to try.

### 5.3 Accessibility by construction in the form renderer
`WxFormActivity` (1,532 lines) draws add-on dialogs as real Android widgets. Add a conformance test that walks the rendered tree and asserts every widget type maps to a labelled, focusable, stated node, and fails when a new widget type is added without a mapping. Add-ons are third-party code; their accessibility should not depend on the add-on author.

**Done when:** the test fails if a widget is added without an accessibility mapping, and the 21 bundled add-ons' dialogs all pass it.
**Size:** L.

### 5.4 Focus order and headings
Walk every screen with TalkBack in place of Nvidiator and check reading order, heading semantics, and that the first focus lands somewhere sensible. This is a two-hour job per release and it catches things tests cannot.

**Done when:** a written pass over each screen, with issues filed.
**Size:** M.

### 5.5 The recovery and permission screens
`RecoveryActivity`, `PermissionsActivity`, the All Files access prompt and the add-on install dialog are the screens a user meets when something has already gone wrong. Each must be operable with TalkBack alone, in the user's language, with every option spoken.

**Done when:** each screen is driven end to end with TalkBack only, recorded.
**Size:** M.

### 5.6 Keyboard, switch and voice access
Full hardware-keyboard navigation of the app's own UI, plus a smoke test with Switch Access and Voice Access. Cheap, and it matters for users with multiple disabilities.
**Size:** M.

### 5.7 Two blind testers, scripted tasks
Seven tasks on their own phones: make a call, read a message, dismiss an alarm, change the speech rate, install an add-on, recover from a hang, uninstall. Their findings are worth more than any amount of code review, and they will find things neither of us would think of.

**Done when:** written findings, issues filed, fixes made, re-test done.
**Size:** L, mostly other people's time.

### 5.8 Braille
Correct the record first: `braille.py` is 90 lines, `brailleInput.py` 43, `brailleTables.py` 30 and `brailleViewer.py` 16. They are stubs, not NVDA's braille implementation, and nothing in Java references them, so braille is absent rather than unwired. The study (`talkback-forks-study.md`, section 3) sets out what TalkBack does and what a port costs.

The order that pays off soonest: build liblouis with the NDK (the same shape of work as the eSpeak build already in flight, 295 tables, about a week), then the on-screen braille keyboard as an `InputMethodService` (two to four weeks, and it is the half of braille that helps a phone user with no display), then HID display output and display keys (four to six weeks), and only then decide whether to vendor BRLTTY for the long tail of serial and RFCOMM displays. [D3]

**Status, December 2026:** the user has no braille display, so display output and BRLTTY are out of scope, and the plan is liblouis then the keyboard. liblouis 3.40.0 now builds for both ABIs with `tools/build_liblouis_android.sh` (the same shape as the eSpeak build: pinned release, SHA-256 checked, rebuilt in CI, never committed), its 273 tables ship as `src/main/assets/liblouis-tables.zip`, `NvidiatorService.ensureLouisTables` unpacks them, and `nvidiator/louis.py` translates text to cells and back through ctypes. `tests/test_braille_louis.py` pins the cells for a known string in grade 1, grade 2 and computer braille.

The keyboard is now in, as an `InputMethodService` typing computer braille: `BrailleKeyboard` owns the chord, the word buffer and the translation boundary and has no Android in it, `BrailleCells` maps cells to characters including the number sign, `BrailleBoard` draws six dots plus space, delete and enter and tracks one finger per dot, and `BrailleImeService` turns the decisions into text, backspaces and speech. `tests/java/run.sh` covers the chord, the word boundary, delete and the failure path. The punctuation row follows English braille as of 24 December 2026: four marks had been left on cells no standard uses, so the cell for an exclamation mark, a hyphen, a slash or an equals sign typed nothing, and dot 6, the capital sign, typed a slash. Two things are unverified without a device: that touch exploration leaves the board alone with TalkBack on, and that ctypes loads liblouis on the phone. Contracted input through liblouis is the next piece, not started.

**The keys were filled row by row, 24 December 2026.** `BrailleLayout.rects` placed key index 0, 1 and 2 across the top row while every other part of the keyboard read an index as a place down a column, so on a phone the key labelled 4 typed dot 2, the key labelled space typed dot 3, the key labelled 3 typed a space, the key labelled 6 backspaced, and dots 3 and 6 could not be typed at all. The grid is now filled down the columns, which is what `dotOf`, `KEY_SPACE`, `KEY_DELETE`, `KEY_ENTER` and the board's labels already assumed, and the labels are written in that order so the drawn board looks exactly as it did. `tests/java/run.sh` checks the dot each position sends, not the index each rect has, and fails on the old grid in six places.

**Done when:** a decision is recorded on scope, and whichever scope is chosen has a test that types a word on the on-screen keyboard and reads a line on a real display.
**Size:** L for the first three pieces, XL for BRLTTY parity. Optional for a 1.0, not optional if braille users are the audience.

**Phase 5 total: 4 to 6 weeks.**
---

## Phase 6: release engineering

### 6.1 Signing
A real upload key, generated once, backed up offline, with the SHA-256 fingerprint recorded in `docs/signing.md`. In CI, the keystore and passwords come from repository secrets; when they are absent the workflow falls back to a debug-signed build and says so in the release body. If Play is a target, use Play App Signing so the upload key can be rotated without a new application ID.

**Done when:** the release APK is signed by a key whose fingerprint is in the docs, and `apksigner verify` passes in CI.
**Size:** M.

### 6.2 Versioning
`versionCode 74` and `versionName "7.4"` are hand-edited today, which is how a versionCode gets reused and an update gets refused. Derive both from the git tag: `v7.5-rc1` becomes versionName `7.5-rc1` and versionCode `N` from a monotonic counter. Never reuse a code; never ship a lower one.

**Done when:** tagging produces the right pair automatically, and a test asserts the new versionCode is greater than the last published one.
**Size:** M.

### 6.3 What a pre-release candidate means here
A build that is marked pre-release on GitHub, is not offered to anyone as stable, carries a versionName suffix, and has a release body saying what it is, what changed, what to watch for, and where the last stable is. The workflow must be incapable of publishing anything else: hard-code `prerelease: true` so there is no input that can turn it off.

**Done when:** the publish job has no code path that creates a non-prerelease release, and the release body is generated from the changelog rather than typed.
**Size:** S.

### 6.4 Changelog discipline
One `CHANGELOG.md` as the source of truth. The README section and the in-app changelog are generated from it. A release that has no entry for its version fails the workflow.

**Done when:** publishing a release without a changelog entry is impossible, and the in-app changelog matches the file.
**Size:** M.

### 6.5 An update channel
There is no self-update today: users get a new version by finding the release page and installing over the old one. Three options: nothing (documented, honest), a "check for updates" that reads the GitHub releases API and offers the APK, or Play. If a check is built, it must be HTTPS-only, verify the downloaded APK's signature against the installed one, never install without confirmation, and be off by default if it talks to the network. [D4]

**Done when:** the decision is recorded, and if built, the signature check has a test.
**Size:** M if built, S if not.

### 6.6 Withdrawing a bad release
Mark the GitHub release as withdrawn, publish a fixed version, and if there is an update check, serve a small blocklist file that says which version is withdrawn and why. Rehearse it once so it takes ten minutes and not an hour.

**Done when:** a rehearsal is documented with timings.
**Size:** S.

### 6.7 Staged rollout
GitHub has no staged rollout. The equivalent is a policy: release candidates first, stable a week later, and the previous stable always kept as an asset. Write it down.

**Done when:** the policy is in `docs/releasing.md`.
**Size:** S.

### 6.8 CI hygiene
Pin actions by SHA, default `permissions: contents: read`, no secrets available to PR builds from forks, artifacts retained 30 days, and a note on what is not reproducible (the pip set and the NDK version are the two moving parts, so pin both).

**Done when:** a review pass over the workflow against those five points.
**Size:** S.

**Phase 6 total: 1 to 1.5 weeks.**

---

## Phase 7: distribution

Two channels now, one later. GitHub releases is the channel he has chosen, F-Droid is the natural second because the app is GPL and F-Droid users expect to build from source, and Google Play is deferred: it matters to him, but it is not in the critical path until he says so. [D5]

The one thing that must not drift while Play is deferred is the All Files dependency. Today the folder watcher and the whole NVDA folder story rest on `MANAGE_EXTERNAL_STORAGE`, which Play does not permit for a screen reader. Do not spread that dependency into new code: anything new that touches shared storage goes through the Storage Access Framework from the start, so that the Play build later is a contained change rather than an excavation.

### 7.1 Keep the All Files dependency contained
Inventory every use of `MANAGE_EXTERNAL_STORAGE` and the raw `/sdcard/NVDA` paths (the folder watcher, the add-on install path, the sound and log folders, `openPath`), and put them behind one interface with two implementations: direct file access for the GitHub and F-Droid build, and a SAF tree URI for the Play build when it exists. Build only the first implementation now, but route every call through the interface so the second is a class and a setting, not a hunt.

**Done when:** one grep for `/sdcard` and `MANAGE_EXTERNAL_STORAGE` returns only that interface and the manifest, and a new feature cannot reach shared storage any other way.
**Size:** M.

### 7.2 Google Play: deferred, with a trigger
Not now, and the plan does not depend on it. When it comes back into scope, this is what it costs, in order of difficulty.

- **All files access is not permitted for this app.** Google's permitted uses are file managers, backup and restore, anti-virus, document management, on-device search, and encryption. A screen reader is none of them. The permission has to come out of the Play build and the NVDA folder has to move to `ACTION_OPEN_DOCUMENT_TREE`, which is better for the user anyway. The interface from 7.1 is what makes this a week rather than a month.
- **Package visibility needs a declaration.** `QUERY_ALL_PACKAGES` is restricted to core functionality that needs broad knowledge of installed apps. A screen reader announcing app names has a defensible case, but it must be declared in the Permissions Declaration Form with that justification.
- **`isAccessibilityTool=true` is correct here** and already set. Google allows it for apps whose core function supports people with disabilities, and it exempts the app from the prominent-disclosure requirement. Keep it accurate; misusing it is how screen readers get removed.
- **The add-on system is allowed but constrained.** Interpreted code loaded at run time is permitted, but Google requires that it "must not allow potential violations of Google Play policies". An add-on that could click ads, scrape, or record call audio is the app's compliance problem. That is the Phase 4 capability model, and it is also where `youtubeSkip` becomes a declaration: an accessibility feature that clicks a skip button is defensible, an undocumented background clicker is not.
- **The paperwork**: privacy policy URL, Data safety form, content rating, accessibility declaration. If his developer account is a personal account created after 13 November 2023, production access also needs a closed test with at least 12 testers opted in for 14 days.

Trigger for bringing it back: he decides to publish on Play, or the app needs Play's update mechanism to reach users at scale. Until then, nothing in Phases 0 to 6 waits on it.

**Done when:** the trigger is recorded, 7.1 is done so the work stays cheap, and the declaration drafts exist as notes rather than as promises.
**Size:** S now, L when the trigger fires.

### 7.3 F-Droid
F-Droid builds from source and checks the result, which is good for this project and demanding.

- **No prebuilt binaries it cannot rebuild.** The three checked-in `.so` files in `src/main/jniLibs` are the problem: F-Droid accepts prebuilt binaries only from trusted sources, and a repo-committed `.so` is not one. Building espeak-ng from source in CI (already in flight) fixes this if the same recipe works in their build server. The 17 `chaquopy_*` wheels and the PyPI set are acceptable as PyPI wheels, but the build must work with no network beyond the allowed sources.
- **No downloading executable code without opt-in consent.** The add-on store and the folder watcher both download and install Python. F-Droid's rule is explicit: consent must be opt-in and must not be harder to decline than to accept, and it must say that the user is bypassing F-Droid's checks. That means a first-run consent screen, not a toggle buried in Settings.
- **Six months of public development**, unless the app has proven users or he maintains other F-Droid apps. The repo has one commit today, so this clock starts when history becomes public.
- **No proprietary tracking or analytics**, which is already true and should stay true.

**Done when:** a clean-container build reproduces the APK, `metadata/com.irondonkey.nvidiator.yml` exists, and the add-on consent screen is in place.
**Size:** L.

### 7.4 Sideloading, which is now the main channel
The abi splits produce three APKs (arm64, x86_64, universal), and a blind user cannot run `uname -m` to pick one. Lead with the universal APK, mention arm64 as the smaller option in one sentence, and say how to update (download, install over, keep settings). Also say what Play Protect will do, because an unsigned-by-Play APK gets a warning and the warning is not readable if the reader is the thing being installed.

**Done when:** the release body template leads with the universal APK and one line on updating.
**Size:** S.

### 7.5 The words on the release page
What it is, what it is not (not NV Access, not NVDA for Android), which permissions it wants and why, and what to do if it goes silent. With Play deferred this is the only shop window there is: the release body and the README's first screen have to say the same things in the same order, and the release body is what a new user reads before installing.

**Done when:** the release template and the README's first screen agree, and a first-time reader can tell what the app does, what it needs, and how to undo it.
**Size:** S.

Policy sources used above:
- https://support.google.com/googleplay/android-developer/answer/16558241
- https://support.google.com/googleplay/android-developer/answer/10964491
- https://support.google.com/googleplay/android-developer/answer/10467955
- https://support.google.com/googleplay/android-developer/answer/11926878
- https://support.google.com/googleplay/android-developer/answer/14151465
- https://support.google.com/googleplay/android-developer/answer/16559646
- https://f-droid.org/docs/Inclusion_Policy/

Note that targetSdk is already 36, which meets Google's requirement from 31 August 2026. That is one thing already right.

**Phase 7 total: 2 to 3 weeks now** (GitHub and F-Droid), plus about a week later if the Play trigger fires.

---

## Phase 8: licence and provenance

### 8.1 Record every bundled binary
21 add-on packages ship inside the APK. One declares a licence (`instantTranslate`, GPL v2 with a URL), four carry copyright headers, none ships a LICENSE or COPYING file, and three (`batteryChime`, `lockChime`, `nvChime`, all authored "Leo") have no author URL and no licence statement anywhere. NVDA add-ons are GPL by convention, so this is probably fine in fact and undocumented in the repo. For a public repo redistributing other people's work, "probably fine by convention" is the gap.

**Done when:** `licenses/` or `NOTICE` lists every shipped bundle with name, author, source URL, licence and the licence text where one exists, and the three chime add-ons are either licensed in writing, replaced with first-party equivalents, or removed. [D6]
**Size:** M.

### 8.2 Settle the GPL version
The headers and `build.gradle` say GPL v2; `LICENSE` is NVDA's licence, which is v2 or later; espeak-ng is GPL v3. Distributing the two together means the combination goes out under v3 or later. Make that explicit and consistent in the README, the About screen, the store listing and the build comment, and leave `LICENSE` itself alone since it already permits it. [D7]

**Done when:** every statement of the licence says the same thing, and `docs/licensing.md` explains why in three sentences.
**Size:** S.

### 8.3 The wheels and the packaged licences
17 `chaquopy_*` wheels, most carrying their licence text inside; the freetype wheels carry only `METADATA`. Add the missing text to the NOTICE, and check that `packaging.resources.excludes += ['META-INF/**']` is not stripping the licence files the other wheels carry. Ship a `licenses/` asset in the APK and assert it contains every bundled licence.

**Done when:** `unzip -l` on the release APK shows the licence assets, and a test asserts the count matches the dependency list.
**Size:** M.

### 8.4 Unofficial-port hygiene
The name, the About screen, the store listing and the icon must not imply NV Access endorsement. The README's first paragraph already does this properly. Keep it in the first paragraph everywhere, add it to the About screen and the store listing, and rename `rootProject.name = "NVDA"` to something that does not read as the upstream project in build logs.

**Done when:** the string "unofficial" and "not affiliated with NV Access" appear on the About screen, the store listing and the README's first screen.
**Size:** S.

### 8.5 A security policy
`SECURITY.md` with a contact address, a response window, and what counts: an add-on escaping the capability model, an unattended install, a path traversal, data exposure. For an app with this permission set, a disclosure route is table stakes.

**Done when:** the file exists and the address receives mail.
**Size:** S.

**Phase 8 total: 1 week.**

---

## Phase 9: internationalisation

73 locale directories ship, 62 with a compiled `nvda.mo`, 61 with `symbols.dic`, 67 with `characterDescriptions.dic`. NVDA's own text is translated. The app's own text is not: 394 `R.string` references against 28 `UiText.get` calls, and `src/main/res` has `values/` and nothing else. `Nodes.fallbackDescribe` is English-hardcoded, so core mode speaks English whatever the user's language is.

### 9.1 Move the app's chrome into resources
Settings labels, buttons, the recovery screen, the watchdog messages, the install dialog, the permission screens. Everything that is not NVDA-sourced text goes through `getString` with a real `values-<lang>` set, and `Nodes.fallbackDescribe` uses the locale.

**Done when:** no hard-coded user-facing English in Java, and the app in German has no English left on any screen.
**Size:** L.

**Four labels and the slider's speech, 24 December 2026.** Four user-facing English strings were still in the Java rather than in `strings.xml`: the usage-hints setting label, the store's "add-ons inside the app" button and its "Help" button, and the slider's percentage, which was spoken as a hardcoded "percent" beside a translated one that already existed in the same screen. The slider's "Set to" prefix and its two end-of-slider messages went with them, so that whole announcement is one string set rather than half of one. `tests/test_own_strings.py` holds the four, and is in the CI list. The rest of 9.1 is still open: the recovery screen, the watchdog messages and `Nodes.fallbackDescribe` are English-hardcoded.

**Five more strings, 25 December 2026.** Five user-facing English strings were still in the Java: the descriptions of three commands (the Actions menu, and the two system bars), which Input help speaks and the Input gestures screen lists, and the online store's "Download from official site" button with the sentence it speaks, on a screen whose every other word is a string. All five are in `strings.xml` now; `tests/test_gestures.py` checks that every command's description comes from there (68 of 68), and `tests/test_own_strings.py` holds the store's two. The store's sentence still says "open it with NVDA", which is the wrong app on Android: the wording is kept as it was here so the change is only about where the words live, and the wording itself is a separate decision. The rest of 9.1 is still open: the recovery screen, the watchdog messages and `Nodes.fallbackDescribe` are English-hardcoded.

### 9.2 Reuse NVDA's translations where the string is the same
A script that maps our keys to NVDA's existing msgids so a string that already exists in 73 languages does not get retranslated. Then a translation platform (Weblate or Crowdin, or plain `.po` in the repo with the same pipeline as NVDA's) for the genuinely new strings.

**Done when:** two languages beyond English are complete, and the process is documented.
**Size:** L.

### 9.3 Locale precedence
Four locales can disagree: NVDA's locale setting, Android's locale, the TTS engine's language, and the app's own resources. Define the precedence, apply it everywhere, and say it in Settings. A German phone with an English NVDA locale and a German engine is a normal case, not an edge case.

**Done when:** a test matrix of six combinations produces the documented result, and the settings panel explains which wins.
**Size:** M.

### 9.4 RTL and long strings
Arabic, Hebrew, Farsi and Urdu; mirrored layouts, and screens that survive German length without clipping. Screenshots per language in the review.

**Done when:** four RTL screens and four long-string screens pass a visual review.
**Size:** M.

### 9.5 Say what is translated where
A generated table: language, NVDA translation, app translation, speech corpus sign-off. In the README and in Settings, so a user can see that their language is half done before they rely on it.

**Done when:** the table is generated from the files, not typed.
**Size:** S.

**Phase 9 total: 3 to 4 weeks.**
---

## Phase 10: maintainability

### 10.1 Split `NvidiatorService`
5,101 lines doing the work of about ten classes: accessibility service, speech pipeline, gesture and key dispatch, clipboard, battery, audio streams, a PCM player, microphone, screenshots, screen text, file and directory pickers, the wx form host, the watchdog, core mode, eSpeak, the NVDA folder scanner and the add-on event fan-out. The other 34 Java files are 25 to 400 lines and mostly do one thing, so the problem is one file, not the codebase.

Do it by extraction, one collaborator at a time, each with no behaviour change and the existing tests as the check: `SpeechPipeline`, `GestureDispatcher`, `Watchdog`, `CoreMode`, `EspeakHost`, `AddonHost`, `ClipboardBridge`, `MediaBridge`. Stop at around 1,500 lines for the service itself. Do not do this before Phase 3, because Phase 3 touches exactly the parts being moved.

**Done when:** no file over about 1,500 lines, the device gate passes unchanged, and the diff for each extraction is reviewable on its own.
**Size:** XL, spread over several weeks, deliberately last among the code work.

### 10.2 Track NVDA drift
Pin the NVDA version in one place (`buildVersion.version` says 2025.3 today), keep `tools/nvda_file_map.json` from 2.2, and add a scheduled job that diffs the pinned release against upstream and reports what changed in the 78 NV Access files, with the local diff for each. A monthly issue is enough.

**Done when:** the job runs on a schedule and its output says, in a paragraph, whether the next NVDA release will break anything.
**Size:** M.

### 10.3 An upgrade playbook
Bump the pin, run the corpus, run the device gate, update the file map, update the compat layer for anything new, ship as a release candidate. Write it once and follow it once.

**Done when:** the playbook exists and one NVDA upgrade has been done with it, timed.
**Size:** M.

### 10.4 The add-on API matrix
For each NVDA add-on API version, what the shim covers, what is stubbed, and what the stub means for an add-on that calls it. Generate it from the `_note()` data the compat layer already collects rather than writing it by hand.

**Done when:** a docs page is generated from real add-on runs.
**Size:** M.

### 10.5 Static analysis and dependency updates
Error Prone or SpotBugs on Java, ruff on Python, and Dependabot or Renovate for Gradle, Chaquopy, the Python version and the action pins. One round of fixes to clear what they find, then keep them on.

**Done when:** all three run in CI, and the first round of real findings is closed.
**Size:** M.

### 10.6 Remove the dead weight
`braille.py` and friends with nothing wired to them, `addonAudit.json` at the repo root leaking a developer path (`/home/user/project/nvidiator-android-0.2/...`) and an old project name, the leftover `wineSynth` paths, the three phantom library entries, and the debug prints in the test files (`DBG3`, `DBG4` in `test_v22_buttons.py`).

**Done when:** a cleanup commit with no behaviour change and a green suite.
**Size:** S.

**Phase 10 total: 6 to 8 weeks** of the total, mostly in 10.1.

---

## Phase 11: support and diagnosis

### 11.1 One-button diagnostics
A bundle the user can produce alone: the log, device model and Android version, the prefs, the add-on list with hashes and grants, the last crash, the speech settings and the locale, written through the Storage Access Framework to a file they can share. No All Files access needed, so this works in both flavours.

**Done when:** a blind user can produce it unaided, it arrives complete, and it is enough to diagnose a silence report without asking a second question.
**Size:** M.

### 11.2 A log that is readable without sight
The log viewer exists. Add spoken summaries ("last error: TTS engine died at 14:32") and a spoken error code the user can read out, mapped to a documented page. "Error 12" is something a person can say on a phone call; a stack trace is not.

**Done when:** `docs/errors.md` lists the codes and the app speaks the code when something fails.
**Size:** M.

### 11.3 A support runbook
Two paths, documented: the exported bundle (works for anyone) and `adb logcat` from a PC (works for a helper). Say which questions to ask and in what order, and what the three most common reports look like.

**Done when:** the runbook is in the repo and has been used once on a real report.
**Size:** S.

### 11.4 Crash reporting
There is none today. Options: nothing (privacy, and honest), or opt-in with a preview of exactly what is sent and a way to read it before sending. For this app, the bundle plus a user who can share it may be enough. [D8]

**Done when:** the decision is recorded, and if nothing is built, `docs/support.md` says so and points at 11.1.
**Size:** M if built, S if not.

### 11.5 Issue templates and triage
Templates that ask for the bundle, the device, and what it said, plus five triage labels: silence, wrong words, crash, hang, add-on. Cheap, and it makes an inbox usable.

**Done when:** templates exist in `.github/ISSUE_TEMPLATE` and the labels are defined.
**Size:** S.

**Phase 11 total: 1 to 2 weeks.**

---

## Phase 12: the gates, the order, the cost

### 12.1 The release gate
A build is a release candidate when all of these are true, and stable when a candidate has been out for a week with no silence report:

1. CI green on 3.11 and 3.13, desktop and instrumented.
2. The speech corpus has no unreviewed diffs, and the language sign-offs are current.
3. The 20-minute spoken gate has been done on a real device by a person, and every item passes.
4. The upgrade matrix has been run (previous version to this one, and back).
5. Direct Boot speaks with the user's own settings on an encrypted phone.
6. The TTS ladder has been exercised on a device by killing the engine.
7. `docs/recovery.md` is accurate, and nothing in it regressed to "needs sighted help".
8. The APK is signed with the recorded key, versionCode is greater than the last release, and the changelog has an entry.
9. No new permission and no new network endpoint without a note in the release body.

Nine items, most of them already covered by a step above. The point of writing them down is that a release can be refused for a reason that is not "I did not feel good about it".

### 12.2 Order, if he only has two weeks
Phase 0, then 2.1, 2.3 (a first 50 cases, not 200), 2.11, 3.1, 3.2, 3.3, 3.4, 3.13, 4.1, 5.1, 6.1 to 6.4, 8.2, 11.1. That is roughly 110 to 140 hours and it gets him a build that says the right thing, does not go silently dead, feels responsive, does not install code by itself, and can be released deliberately. It is not production grade, but it is defensible.

### 12.3 Order, if he has three months
Everything above, plus Phase 1, the rest of Phase 2, 3.5 to 3.12 and 3.14, all of Phase 4, 5.2 to 5.7, and Phase 6 complete. That is a build he can hand to a stranger with a clear conscience, distributed through GitHub releases only, which is the channel he has chosen.

### 12.4 Order, if he wants it to be a real product
Add Phase 9, Phase 11 and the start of 10, then the braille work in 5.8, and F-Droid from 7.3. Google Play stays out until he decides otherwise: when he does, 7.2 is the cost, and 7.1 is what keeps that cost at a week.

### 12.5 The honest cost
Measured in focused hours, at one person who knows the code:

| Phase | Hours |
|---|---|
| 0 Baseline | 15 to 25 |
| 1 Test infrastructure | 50 to 70 |
| 2 Speech correctness (with 2.11) | 65 to 85 |
| 3 Never without a reader (with 3.13, 3.14) | 100 to 145 |
| 4 Add-on trust | 50 to 70 |
| 5 Own accessibility | 60 to 90, plus tester time |
| 6 Release engineering | 25 to 35 |
| 7 Distribution | 40 to 60 now, plus review waiting when Play returns |
| 8 Licence and provenance | 15 to 20 |
| 9 Internationalisation | 60 to 80 |
| 10 Maintainability | 120 to 160 |
| 11 Support and diagnosis | 30 to 40 |

**Total: roughly 630 to 880 hours.** At 15 hours a week of evenings that is 10 to 14 months. At 25 hours a week it is 6 to 8 months. There is no version of this that is a month of evenings, and any plan that says otherwise is counting the writing and not the testing.

The cheapest honest subset, the one in 12.2, is about 125 hours. The subset that makes it safe to recommend to a stranger, in 12.3, is about 350. Everything beyond that is distribution, translation and the refactor, which are real work but not the same kind of risk.

### 12.6 What not to do
- Do not add features in any phase before Phase 3 is done. Every new surface is another way to go silent.
- Do not build the add-on sandbox (4.8). The capability model gets most of the consent value for a fraction of the cost.
- Do not bring Play back into scope before Phase 4 and 5 are done. A rejected submission costs more time than the work it was skipping, and 7.1 is what keeps that work cheap.
- Do not translate the app's own strings before they stop changing. Phase 9 after Phase 5, not before.
- Do not split `NvidiatorService` until Phase 3 has stopped moving it.

---

## Decisions for him

| # | Decision | Where | Why it needs him |
|---|---|---|---|
| D1 | A guard process, with its memory and battery cost, or accept that a hard wedge needs a force-stop | 3.5 | Only he can accept the cost; it is the only fix for the worst case |
| D2 | Settled: `youtubeSkip` stays, on by default, made discoverable and switchable. Play declaration when Play returns | 4.4, 7.2 | His reasoning is recorded; only the Play declaration is still open |
| D3 | Braille scope: on-screen keyboard only, plus HID displays, plus BRLTTY parity | 5.8 | It is two to three months of the total |
| D4 | Self-update check, or manual updates only | 6.5 | Privacy and network policy |
| D5 | Play deferred. Trigger: he decides to publish there, or needs its update mechanism | 7.1, 7.2 | Recorded, not open; 7.1 keeps the cost at a week when it fires |
| D6 | The three chime add-ons: permission, replacement, or removal | 8.1 | They are someone else's work |
| D7 | State GPL v3 or later | 8.2 | Licence statements are his to make |
| D8 | Crash reporting, opt-in or none | 11.4 | Privacy stance |
| D9 | Keep `com.irondonkey.nvidiator`, or change it before any store upload | 7.2 | The application ID cannot change after the first upload |
| D10 | The NVDA version to pin, and how often to move it | 10.2 | It sets the compatibility target for add-ons |
| D11 | Whether the 20 bundled add-ons ship at all, or the store becomes the only source | 4.4 | It removes 20 unlicensed binaries from the APK in one decision |

---

## What this plan assumes

- The five in-flight changes land as described. If the wording fix is narrower than the full contract (2.1), Phase 2 grows by about a week.
- No APK has been built or run in this environment. Every claim about build behaviour comes from reading `build.gradle` and the source, so 0.7 and 1.4 are the first steps that will either confirm or contradict it.
- The 21 bundled add-ons were read, not audited for behaviour. 4.4 is where that changes.
- The latency numbers and the braille scope come from `talkback-forks-study.md`. The millisecond figures there are the forks' own published measurements on their own hardware, not mine, and Nvidiator's own numbers are unknown until 2.11 measures them.
- Google's and F-Droid's rules are quoted from their published policy pages as of today. Policy text changes; the links are in Phase 7 so the next reading is cheap.
