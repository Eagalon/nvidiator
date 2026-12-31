# Building Nvidiator from source

This page is for someone who wants to build the app rather than install a release: a contributor,
a tester with a phone and a laptop, or anyone who wants to see a change run before trusting it. It
goes from a clean machine to a debug build installed on a phone, and it says what the checks are and
why they exist.

You do not need any secret, account or key to build and test. Everything below works from a plain
clone. The signing keys and the reporting key belong to the project owner and are not in the
repository; what that means for you is in the last two sections, and it does not stop you building
anything.

## What you need installed

- A JDK, version 21. CI uses Temurin 21; the app's own source and target level is Java 11, so a
  newer JDK works as long as Gradle accepts it.
- The Android SDK, with the platform the app compiles against (`compileSdk` 36), a recent
  build-tools, the platform tools for `adb`, and the emulator if you want to run the device checks.
- The Android NDK, version 27.2.12479018. The two native libraries below are cross-compiled with it,
  and CI installs exactly that version.
- cmake 3.22.1, which CI installs beside the NDK. The app has no native build of its own yet; this
  is what the Android Gradle plugin wants on the machine.
- Python 3.13. The app embeds Python through Chaquopy, which targets 3.13 here and needs a build
  interpreter of the same version. If it cannot find one, name yours in `local.properties` as
  `python.build=/usr/bin/python3.13`.
- `git`, and a phone on Android 7.0 (API 24) or newer, or an emulator.

Gradle comes with the repository through the wrapper, so `./gradlew` is all you need; do not install
a Gradle of your own.

## Get the code

```
git clone https://github.com/Eagalon/nvidiator
cd nvidiator
git checkout dev
```

Work on `dev`, and target it with pull requests. That is the branch CI builds, and it is where the
work is.

Point Gradle at your SDK if it does not find it by itself: either open the project once in Android
Studio, which writes `local.properties`, or write `sdk.dir=/path/to/Android/Sdk` in it. That file is
not committed.

## Two things are built, not committed

The repository carries no binaries. The speech engine, the braille library and their data files are
rebuilt from pinned upstream tags, so the tree never holds a `.so` or a data file that cannot be
regenerated from the source it came from. Until you build them, the app compiles but has no voice
and no braille, so build both first.

```
export ANDROID_NDK_HOME=$ANDROID_SDK_ROOT/ndk/27.2.12479018
sh tools/build_espeak_android.sh
sh tools/build_liblouis_android.sh
python3 tools/build_catalogue_snapshot.py
```

The first writes `src/main/jniLibs/arm64-v8a/libespeak-ng.so`, the same for `x86_64`, and
`src/main/assets/espeak-ng-data.zip` with the compiled voice data. The second writes `liblouis.so`
for both ABIs and `src/main/assets/liblouis-tables.zip`. Each script explains at the top what it
builds and why, including why the voice data comes from a host build: eSpeak compiles its own data
by running its own binary, and an Android binary does not run on the machine doing the building.

The third writes `src/main/assets/addonStore/catalogue-en.json`, a trimmed copy of NV Access's
add-on catalogue, about 300 KB. The app's add-on store reads the live catalogue over the network and
keeps a copy, so the bundled one is used only on a first run with no connection, where an empty list
would be the only thing a person met. It is not committed: the build fetches it, and the build fails
rather than shipping a stale or partial copy. `tests/test_addon_catalogue_snapshot.py` checks what
it produced.

CI passes `-PrequireEspeak` and `-PrequireBraille` to Gradle, which turns a missing piece into a
readable build failure instead of an APK that installs and then cannot speak. Use the same flags if
you want the same guarantee:

```
./gradlew assembleDebug -PrequireEspeak -PrequireBraille
```

Without them the build succeeds with whatever is present, which is useful when you are working on
something that has nothing to do with speech.

## Build and install it

```
./gradlew assembleDebug
adb install -r "$(find app/build/outputs -name '*arm64-v8a-debug.apk' | head -1)"
```

That builds one APK per ABI plus a universal one. The package is `com.irondonkey.nvidiator.sidebyside`,
which is deliberate: it installs beside the original author's Nvidiator instead of replacing it, so
you can keep a working screen reader on the phone while you test this one.

If your phone is on arm64, install the arm64 APK as above; for an x86_64 emulator, use the
`x86_64-debug.apk` one instead. The build is debug-signed with a key Android's build tools generate on
your machine, which is normal for a debug build and is the reason a build from your machine will not
install over a release build from the project's own keys.

To give this build the permission for the one-step TalkBack switch, use its package name, which the
app also prints in Settings, Add-ons:

```
adb shell pm grant com.irondonkey.nvidiator.sidebyside android.permission.WRITE_SECURE_SETTINGS
```

## Run the tests

Two sets, and both are quick.

```
sh tests/java/run.sh
```

That runs the Java decision tests: the small classes that decide which update a build is offered, and
which channel it belongs to. They need nothing but a JVM, and they are the tests to run when you
change any rule about versions or updates.

The Python tests are the same list CI runs, and they need the two native builds above:

```
for t in test_about test_addon_api_version test_addon_library test_addons test_braille_louis test_bridge \
         test_changelog test_console test_displaystring test_emulator_gate test_espeak_files test_exit_codes \
         test_announcement test_apk_certificate test_fork_pull_requests test_gestures test_patch \
         test_health test_inbox_gate test_keystores test_menu test_notifications test_own_strings test_package_name \
         test_publish_version test_python_archives test_settings_panel \
         test_report test_reports test_store test_ticket_client test_update test_v26_speech test_walkthrough test_wx; do
  echo "== $t"
  python3 "tests/$t.py" || exit 1
done
```

Other files in `tests/` exist and are not in that list: they need fixture add-on bundles and an
NVDA source tree from a build machine, so they are not part of a plain clone's run. A test that fails
for a missing fixture says which file it wanted.

## The debug door, and the device checks

Most of the app's screens are `android:exported="false"`, on purpose: nothing outside the app should
be able to open the report screen and make it send something. That makes a device test awkward, since
a test drives the app from the shell. The answer is a door that exists only in the debug variant:
`src/debug/java/com/irondonkey/nvidiator/DebugTrampoline.java`. It forwards the extras it was given
and finishes at once.

```
adb shell am start -n com.irondonkey.nvidiator.sidebyside/com.irondonkey.nvidiator.DebugTrampoline \
  --es target about     # opens Help, About
  --es target update    # opens Check for updates
  --es target core      # starts the Python core and nothing else
  --es target a11ydump  # writes the active window's accessibility tree into the log
  (no target)           # opens Report a bug, and with --ez autosend true sends it
```

`a11ydump` exists because the emulator's own `uiautomator dump` is not a screen reader: on this
app's screens it reported thirteen nodes and none of their descriptions, on a screen full of buttons
and spinners. The descriptions were there for a person and missing for the tool. So the tree is read
from the app's own accessibility service, `getRootInActiveWindow()`, which hands over the same
`AccessibilityNodeInfo` the platform gives a screen reader, and one line per node goes to the log
under the tag `NvidiatorA11y`: class, text, description, checked state and where the node sits, so a
check can both read the words and tap the thing. `src/debug/java/.../A11yDump.java` does the
walking; the device checks read the log. A description is only right if the node carries it, and
that is now measured on the tree a reader actually gets.

Starting the app does not start Python. On a phone the accessibility service does that when the
reader is turned on, and the screens that need it start it themselves, so a test that needs the core
has to ask for it, which is what `target core` is for.

The release build has none of this: `tools/check-manifests.sh` checks that the door and the report
screen's autosend extra are absent from the release manifest, and CI prints both manifests so the
rule is visible rather than assumed.

The scripts below use that door, and CI runs them on an emulator for every build:

- `tools/emulator-install-check.sh` installs the debug APK, files one real report through the app,
  and prints the ticket reference it got back. It proves the app installs and that a report reaches
  the tracker from inside an installed build, not from a test of the client module alone.
- `tools/emulator-about-check.sh` opens Help, About, keeps screenshots of it and prints its text in
  order. It proves what the screen shows on a real Android, as pictures a person can look at.
- `tools/emulator-update-check.sh` runs a small HTTP server on the machine running the emulator,
  serving a GitHub-shaped release list with a newer build on the same channel, and starts the app
  with that feed. It proves the app asks, decides the build is an update, and downloads it.
- `tools/emulator-crash-check.sh` crashes the app on purpose through the debug door, then reads
  what it left behind: the stack, the last log lines and the build, in the app's own files. It
  proves the crash report is written and that the next start offers to send it, which is the only
  way to know that a crash will be visible rather than lost with the process.
- `tools/emulator-editor-check.sh` opens the report screen, opens the preview, deletes one spoken
  line from the first file, uses the result, and reads the text the app would upload out of its own
  directory with `run-as`. It proves a trimmed file reaches the uploader trimmed, that its header
  says a person trimmed it, that the removed line is gone, and that the sha256 of the bytes is the
  sha256 the app logged. With `file_report` ticked it sends as well, and compares that hash with the
  hash the tracker answers for the file it stored.
- `tools/emulator-settings-check.sh` opens Settings with a core that never comes up, so the
  language list is empty, and reads the saved language before and after. It proves the saved
  setting survives a visit in that state, which is the audit's worst finding: the spinner seeded
  itself at index 0 and wrote the empty choice over the language.
- `tools/emulator-addon-check.sh` installs a real add-on packed into the app, opens its settings
  panel, and reads every checkable node's description from the tree. It proves a check box is
  described by its label and that the state comes from the platform once, not twice, and that
  pressing OK does not take the app down.
- `tools/emulator-a11y.sh` is the one way every check reads the screen: it dumps the tree and then
  asks the platform which activity is in front, and refuses a tree that is not from the window the
  check expected. The expected window is the activity, not the title, because the app's own Settings
  screen and an add-on's settings panel share a title and are different activities. A check that
  parses a tree it cannot vouch for will eventually parse the wrong screen and describe its contents
  as the thing it was looking for.
- `tools/emulator-voice.sh` gives the emulator a default speech engine before a check turns the
  reader on, named by the package the image has and read back so the log shows it took. The image
  ships an engine but leaves `tts_default_synth` unset, and the app then does what it promises: no
  voice at all, so it takes its accessibility service off. That is right on a phone and fatal to a
  check, and it is what made two checks look like the app was dropping its service.
- `tools/emulator-speech-net-check.sh` proves that net both ways on a device: it disables the phone's
  engine, turns the reader on, and asserts the app takes itself off and says why in its log; then it
  puts the engine back and asserts the reader comes on, has speech, and is still bound twenty-five
  seconds later. A slow or cold engine cannot be made on an emulator and a locked start is not
  reachable from these checks, so those two paths are covered by the JVM tests in `tests/java`
  instead, and the check's own header says so.
- `tools/emulator-warm-up.sh` leaves the app closed and then running with its core up, because a
  check that drives a screen needs the app in a known state first: a screen left open swallows the
  next intent instead of opening the door.

To run them yourself, start your emulator, build a debug APK, and run them in that order. They take
the package name from the tree and need `adb` on the path.

## Release builds, and why yours will be debug-signed

`./gradlew assembleRelease` builds the release variant, but signing it needs four values that are
not in the repository and will not be: `NVDA_KEYSTORE_FILE`, `NVDA_KEYSTORE_PASSWORD`,
`NVDA_KEY_ALIAS` and `NVDA_KEY_PASSWORD`. Each update channel has its own key, and those keys are the
project's identity on that channel. Without them a release build is unsigned and cannot be installed,
so the honest thing to do is build the debug variant and expect a debug signature. That is not a
limitation of your setup; it is how the project keeps its keys.

CI does the same thing: with no keystore secret it builds a debug APK, names it plainly, and the
publish job refuses to publish anything debug-signed. A build from a fork's pull request is in that
position by design, because GitHub does not give a fork's workflow this repository's secrets.

The keys themselves are made by one command that writes four keystores and the sixteen values the
repository secrets take, prints no password, and refuses to run twice because a new key is a new
identity:

```
python3 tools/make_keystores.py --out ~/nvidiator-keys
```

That is the owner's job, not a contributor's, and the keystores have to be backed up offline: lose
one and no future build can update that channel's installs, because Android only replaces an app with
one signed by the same key. The full picture, including what moving between channels costs, is in
[docs/update-channels.md](update-channels.md).

## The reporting key

A build without `NVDA_INGEST_KEY` still installs, speaks and updates; it cannot file a bug report.
Put it in the environment, or as `ingest.key` in `local.properties`, if you have it. CI requires it
for this repository's own runs through `-PrequireIngest`, and does not ask for it on a fork's pull
request, so everything that does not need the key still runs there. See
[CONTRIBUTING.md](../CONTRIBUTING.md).

## Where the documentation is

- `docs/getting-started.md` is the walkthrough for a person using the app, not building it.
- `docs/update-channels.md` is how channels, versions and update paths work.
- `docs/patch-updates.md` is how an update arrives as a patch instead of a whole APK.
- `docs/production-plan.md` is the record: what is planned, what is done, and what "done" means.
- `docs/analysis.md` is the audit this fork started from.
- `docs/nvidiator-75-comparison.md` is the comparison with the original author's 7.5 source.
- `docs/whats-new.md` is what the original author lists as new, for this port to implement.
- `docs/fork-study.md` is the study of TalkBack and its forks.
- `AGENTS.md` is the house rules for anyone working in this repository.
- `LICENSING.md` is what the licences mean for redistribution.
