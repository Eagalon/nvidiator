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

Each channel has its own APK signing key. A key is an app's identity to Android: a build signed with
another channel's key cannot install over it, so a dev build cannot land on a stable install and a
stable build cannot overwrite a dev one. The cost is the same fact seen from the other side, and it
is real: **moving between channels is an uninstall and a fresh install**, never an in-app update.

Until the four keys exist, every build is debug-signed with a key Android's build tools make fresh on
the machine that builds it. That is why an update by patch cannot work yet: a patch rebuilds the APK
the phone has installed, and that APK has to be replaced by a build signed with the same key.

### Making the four keys

One command, no prompts, no passwords typed anywhere:

```
python3 tools/make_keystores.py --out ~/nvidiator-keys
```

It writes `nvidiator-stable.jks`, `nvidiator-rc.jks`, `nvidiator-beta.jks` and `nvidiator-dev.jks`,
each a PKCS#12 keystore with its own alias (`nvidiator-stable` and so on), its own 32-character
password, and a 4096-bit RSA key valid for 10000 days. Beside them it writes `secrets.env`, which
holds the sixteen values the repository secrets take, and `BACKUP.txt`, which says what to keep. It
prints no password and no base64 blob, and it checks that no two channels share an alias, a password
or a certificate.

It refuses to run a second time. A new key would be a new identity, and every install on that channel
would have to be uninstalled; if that is really what you want, delete the directory first and accept
that cost.

### What has to be backed up, and where

The four `.jks` files and `secrets.env`, offline, in a password manager or vault, with a second copy
somewhere else. They are each channel's identity. Lose a keystore or its password and no future build
can ever update that channel's installs, because Android only replaces an app with one signed by the
same key; the recovery is a new key and everyone on that channel uninstalling and installing again.
Anyone who has a keystore and its password can sign a build that installs over it, so they are
secrets in the ordinary sense.

### Putting them into the repository

```
python3 tools/make_keystores.py --out ~/nvidiator-keys --set-secrets --repo Eagalon/nvidiator
```

That reads `secrets.env` and sets, for each channel, `ANDROID_KEYSTORE_BASE64_<CHANNEL>`,
`ANDROID_KEYSTORE_PASSWORD_<CHANNEL>`, `ANDROID_KEY_ALIAS_<CHANNEL>` and
`ANDROID_KEY_PASSWORD_<CHANNEL>`, without printing any of them. It makes no new key, so it is safe to
run again on the same directory.

A channel with its own key never falls back to another channel's, because that would be the very
install the keys exist to prevent. The unsuffixed `ANDROID_KEYSTORE_BASE64` and its companions are
used only while a channel has none of its own; they are what a single-key repository had before the
split.

Nothing else is needed. `build.gradle` reads `NVDA_KEYSTORE_FILE` and the three values, the workflow
writes the keystore from the secret, and the publish job stops refusing a debug-signed APK. The next
build on that channel is release-signed.

Every install made before that change has to be uninstalled once more, because Android will not
replace an app signed by another key. After that, updates install over the previous build within a
channel, and patches can be used.

## Where the documentation is

- `docs/production-plan.md` is the record: what is planned, what is done, and what "done" means for
  each step.
- `docs/analysis.md` is the audit this fork started from.
- `docs/nvidiator-75-comparison.md` is the comparison with the original author's 7.5 source.
- `docs/fork-study.md` is the study of TalkBack and its forks.
- `AGENTS.md` is the house rules for anyone working in this repository.
- `LICENSING.md` is what the licences mean for redistribution.
