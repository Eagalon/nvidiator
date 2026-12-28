# Updating by patch instead of 120 MB

An update used to be a 120 MB download every time. Most of an APK does not change between two builds:
in the 0.2.1 build 9 to build 9 patch 2 pair, 300 of the 308 entries were byte-identical and 80 MB of
the 120 MB was untouched. So the app now downloads a patch, rebuilds the new APK from the one it has,
and installs that. The patch for that pair was 12.2 MB, about a tenth of the APK.

Nothing about the safety of an update changed. A patch is only ever used when the app can prove three
things: that it was built from the exact APK this phone has installed, that the patch is the one the
release published, and that the file that comes out is byte for byte the published APK and is signed
with the key this app is signed with. Any doubt at all falls back to the full download.

## Why that patch was 12 MB, and the one setting that makes the next one smaller

Most of those 12.2 MB were not a change. 80 MB of the APK was byte-identical and 300 of the 308 zip
entries matched, but the Python archives did not. Chaquopy compiles every module to a `.pyc` while the
APK is built, and a `.pyc` carries the source file's modification time in its header. A fresh
checkout, and a fresh pip install, stamp those files with the time of the build, so the same source
built twice gave different bytes in 1,605 of the 2,582 modules of `requirements-common.imy` - and all
but 14 of those differed only in that four-byte field. The patch carried the archives so the rebuilt
APK would match the published one; it had nothing else to do.

The build now sets `SOURCE_DATE_EPOCH` (in the `env:` block of `.github/workflows/android.yml`), and
`py_compile` then writes a hash of the source in place of the timestamp. Two builds of the same source
produce the same archives, so a patch carries only what a person actually changed.
`tests/test_python_archives.py` checks the mechanism and that the build sets it.

A patch that is a tenth of the APK when almost nothing changed is telling you the build is not
reproducible, not that the change was large.

### What it measures, before and after

| Pair | What changed | Patch |
| --- | --- | --- |
| `0.2.1+build.9` to `0.2.1+build.10` (build 9 patch 2) | real changes, and the archives above | 12,184,737 bytes |
| `ea9f27d` to `3b6fa25` | the About screen: Java, strings, tests | 368,180 bytes (0.31%) |
| `de12eb8` to `3b6fa25` | nothing in the app; only tools and the workflow | 6,706 bytes |

The last row is the one that says the build is reproducible now: two builds whose app source is
identical produce APKs that differ by the signing block and nothing else. Before, the same pair
would have carried every Python archive.

## What a release publishes

The publish job runs `tools/publish_patches.py --channel <the release's channel>` after the release exists. It takes the newest release
and the one before it, downloads their APKs for each ABI, and builds one patch per ABI with
`tools/make_patch.py`. It publishes the patch, and then the manifest, to the patch host:

```
https://ttbot.cinovasoft.com/nvidiator-updates/rc/manifest.json
https://ttbot.cinovasoft.com/nvidiator-updates/rc/nvidiator-0.2.1-build.9-to-10-arm64.patch
```

One path per channel - `stable`, `rc`, `beta`, `dev` - and an install reads only its own channel's
manifest. A stable build cannot be offered a dev patch even by mistake, and the publish job writes to
the path of the channel the version names, never to another one.

The manifest lists every patch that is still useful, so someone a build behind can patch too:

```json
{"format": 1,
 "patches": [
   {"name": "nvidiator-0.2.1-build.9-to-10-arm64.patch",
    "url": "https://ttbot.cinovasoft.com/nvidiator-updates/nvidiator-0.2.1-build.9-to-10-arm64.patch",
    "abi": "arm64-v8a",
    "base": "0.2.1+build.9",
    "result": "0.2.1+build.10",
    "size": 12184737,
    "sha256": "...", "resultSha256": "...", "resultSize": 120136616, "baseBytes": 120123116}]}
```

Three rules the release keeps:

- **A patch is only published when it is worth it.** If it is not below 75% of the APK, it is not
  published at all: the saving is gone and the applier is one more thing that can fail.
- **Nothing about this can fail the release.** The step runs after the release is created and is
  allowed to fail without turning the job red. A missing patch only means the app downloads the whole
  APK, which is what it did before.
- **No token, no patches.** Without the `NVDA_PATCH_TOKEN` secret the step says so and stops.

The host serves the manifest with `no-store` and the patches as `immutable`, because a patch is never
edited in place: a new pair is a new name. A missing manifest is a 404, and the app reads that as "no
patches", not as an error.

## What the app does

`src/main/python/nvidiator/patchUpdate.py` does the work, and `UpdateActivity` calls it before it
starts a full download:

1. Fetch the manifest. A 404, an empty file or a format it does not know means no patches.
2. Pick a patch whose `base` is the version installed **and** whose `abi` is this phone's **and**
   whose `result` is the version being offered. Nothing else is considered.
3. Download it over HTTPS, capped at 64 MB, and check the patch's own sha256 against the manifest.
4. Apply it to the installed APK (`ApplicationInfo.sourceDir`), streaming both ways: a `COPY` seeks in
   the installed APK and writes what it finds, an `ADD` inflates a deflated run. Memory stays at one
   chunk, so a phone with little RAM is fine.
5. Check the result: the length the patch promised, then its sha256, then the manifest's own
   `resultSha256`.
6. Ask Android for the signature of the rebuilt file and compare it with the signature this app was
   installed with. A different key means the file is deleted and the full download runs.
7. Only then hand it to the package installer.

Every failure at any of those steps deletes what was produced and returns a reason, and the caller
does what it always did. The app logs `UPDATE-PATCHED` when a patch was used, and
`UPDATE-PATCH-SKIPPED` or `UPDATE-PATCH-REJECTED` with the reason when it was not, so an emulator run
can tell which path happened.

## How a device applying a patch is proved

`tools/emulator-patch-check.sh` is the check for the last step, and it runs only when a dispatch asks
for it (`patch_check`), because it replaces the installed app with a published build. It installs the
published base build's x86_64 APK, checks that the manifest entry was built from exactly those bytes
and produces exactly the published result, and then drives the app the way a person does: the main
screen, "Check for updates", "Download and install". A published build is a release build and carries
no debug door, so the screen is read with `uiautomator` - the app's own dump receiver only exists in a
debug build - and the check refuses a tree that does not belong to the window it expects, as every
device check does.

It then reads the app's own `UPDATE-PATCHED` line, checks the byte counts against the manifest, and
hashes the file the app produced, pulled from the device with `adb root`, against the published APK.
A device that ends up with a file byte-identical to the published one has applied the patch.

What it proves is fetch, apply and verify. What it does not prove is that a person tapped Install on
a patched APK: the download service never installs by itself and the check stops before the installer
opens. That step is either a tap a check makes on Android's own dialog or the owner's, on a phone.

## The patch format

Written down at the top of `tools/make_patch.py`. A header names the base APK by sha256, the result by
sha256 and length, and then the file is a list of steps: copy a run of the base, or add a deflated
run. It is not bsdiff on purpose: bsdiff needs the whole file in memory to build its suffix array (it
was killed on a 120 MB APK here) and a bsdiff patch applied on a phone wants a few times the file size
in RAM. The builder uses the zip's own entry boundaries first, so an unchanged entry costs 13 bytes,
and a rolling-hash match inside the entries that did change, so a small edit to a compressed archive
costs its edit rather than the whole archive.

## What this does not solve

- **The first install.** It is still the full APK. A patch only helps an update.
- **Anyone more than one build behind**, unless a patch for that pair is still in the manifest. The
  release step publishes the newest pair; publishing more pairs is a `--pairs` argument away.
- **The size of the app.** 55 MB of the 120 MB is the 20 bundled add-ons, 48.7 MB the Chaquopy
  runtime and 9.2 MB the eSpeak voice data. Splitting those out is a separate decision.
- **Reproducible Python bytecode.** Chaquopy rebuilds its import archives on every build, and their
  compressed bytes change wholesale even where no code changed, which is why 10.3 MB of the 12.2 MB
  patch is one file. Making those archives deterministic would take a patch like this to a couple of
  MB. That is the next thing to do here, not more patcher work.
- **A different signing key per build.** The applier checks the signature, but with a fresh debug key
  every build no update can install over the previous one anyway, so a patch has nothing to apply
  itself to. A stable release key has to come first; see `docs/update-channels.md`.
