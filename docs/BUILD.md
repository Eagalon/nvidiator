# Building, testing and installing Nvidiator

These are the fork's build and install notes, moved out of the README when the project's own README
took its place. The README is the story of the project; this is the part you need when you are
building it or putting it on a phone.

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

The reporting key is not in the tree either: `NVDA_INGEST_KEY` in the environment, or `ingest.key`
in `local.properties`, and a build without it still works but cannot file a bug report. CI requires
it for this repository's own runs and passes `-PrequireIngest`; a pull request from a fork has no
secret to pass, so it builds without the key and everything else still runs. See
[CONTRIBUTING.md](../CONTRIBUTING.md).

CI does all of this on every push to `dev` and on every pull request, and uploads the APKs as an
artifact. Publishing is manual only, by `workflow_dispatch` with the publish box ticked; the tag is
the version, and the release is flagged pre-release unless the tag names the stable channel. See
[docs/update-channels.md](update-channels.md).

## Signing a release

Every build so far is debug-signed with a key Android's build tools make fresh on the machine that
builds it. That is why every release note says to expect an uninstall first, and it is why an update
by patch cannot work yet: a patch rebuilds the APK this phone has installed, and that APK has to be
replaced by a build signed with the same key.

Signing properly is four steps, and the first two are the owner's:

1. Make one key per channel, once, on a machine he controls (`-alias nvidiator-stable`,
   `-alias nvidiator-rc`, and so on):

   ```
   keytool -genkeypair -keystore nvidiator-release.jks -alias nvidiator -keyalg RSA -keysize 4096 -validity 10000
   ```

2. Keep two copies of `nvidiator-release.jks` and its passwords somewhere he controls. It is the
   app's identity: lose it and no future build can ever update an installed app, and anyone who has
   it can sign a build that installs over this one.

3. Add the secrets. Whether this is one key for every channel or one per channel is his decision and
   is still open (per-channel keys make each channel its own app, so changing channel would mean
   uninstall and reinstall); the workflow reads whichever is there. For one key for every channel,
   use the four unsuffixed names. For a key per channel, add the channel's name to each of the four -
   `_STABLE`, `_RC`, `_BETA`, `_DEV` - and the workflow signs with the key of the channel in the
   version. The per-channel names are:
   `ANDROID_KEYSTORE_BASE64_STABLE` (`base64 -w0 nvidiator-stable.jks`),
   `ANDROID_KEYSTORE_PASSWORD_STABLE`, `ANDROID_KEY_ALIAS_STABLE`, `ANDROID_KEY_PASSWORD_STABLE`,
   and the same four for `_RC`, `_BETA` and `_DEV`, each from its own key. A channel with its own key
   never falls back to another channel's, because that would let one channel's build install over
   another's; the unsuffixed `ANDROID_KEYSTORE_BASE64` and its companions are used only while a
   channel has none of its own, and are what a single-key repository had before the split.

4. Nothing else. `build.gradle` reads `NVDA_KEYSTORE_FILE` and the three passwords, the workflow
   writes the keystore from the secret, and the publish job stops refusing a debug-signed APK. The
   next build is release-signed.

Every install made before that change has to be uninstalled once more, because Android will not
replace an app signed by another key. After that, updates install over the previous build, and
patches can be used.

## Where the documentation is

- `docs/production-plan.md` is the record: what is planned, what is done, and what "done" means for
  each step.
- `docs/analysis.md` is the audit this fork started from.
- `docs/nvidiator-75-comparison.md` is the comparison with the original author's 7.5 source.
- `docs/fork-study.md` is the study of TalkBack and its forks.
- `AGENTS.md` is the house rules for anyone working in this repository.
- `LICENSING.md` is what the licences mean for redistribution.
