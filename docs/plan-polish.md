# Plan: what comes after 0.2.2

The decisions are taken. This is what each one means in code, in the order it should be built, and
what each costs. Nothing here is built yet.

Effort is relative: S is a day's work and thinking, M is a few, L is a week or more with real design
in it. No dates.

## The decisions, as they stand

1. **What the APK ships.** Two add-ons: `navSounds`, installed and enabled on first start, and
   `youtubeSkip`, bundled but not enabled. The other 22 leave the APK for a repository of the
   owner's. `NOTICE.md` goes with them unchanged, and the repository gets a licence file of its own.
2. **The catalogue.** That repository is a second catalogue source, baked into the app, always
   present and not removable. There is no screen for adding a source, and no support for a
   catalogue a person pastes in.
3. **Verification.** Checksums only. The app verifies each package's SHA-256 against the catalogue
   entry it came from, and nothing else. This was decided with the trade-off understood: a
   catalogue is trusted because it is compiled into the app, and a package is trusted because its
   hash matches that catalogue. There are no publisher signatures and none are planned.
4. **The name.** The launcher name stays **Nvidiator**, because this port is now the original app.
   Separation moves inside: the version appears in every update notification and on the update
   screen, and the app notices the old `com.irondonkey.nvidiator` package and says so once, naming
   it, so the person knows which one to remove.
5. **Updates.** The check moves out of `MainActivity` into the accessibility service, so it no
   longer depends on the app being open, and the download moves into a foreground service, so
   leaving the screen does not kill it. Android still requires a final confirming tap in its own
   installer; without device-owner rights there is no way around that, and this plan does not
   pretend otherwise.
6. **The two reader features.** The rotor comes last. Long press is on hold until the tester says
   what they pressed and what they expected, so nothing is designed for it here.

## 1. Bundling: two add-ons in, 22 out

**What changes in the tree.**

- `src/main/assets/addonLibrary/`: keep `navSounds.nvda-addon` (6.6 MB), delete the other 22
  bundles, rewrite `library.json` to the one entry that remains, and rewrite `NOTICE.md` to the
  rows that still apply. That is about 35 MB off the arm64 download (42.3 MB today, 6.6 MB after).
- `src/main/assets/addons/youtubeSkip.nvda-addon` stays where it is (1,278 bytes).
- `NvidiatorService.defaultAddOnAsset()` (`NvidiatorService.java:4284-4301`) copies
  `addons/youtubeSkip.nvda-addon` out of the assets. It becomes the function that copies
  `addonLibrary/navSounds.nvda-addon`, and it should be renamed to say so.
- `NvidiatorService.java:240`, where `Addons.installDefault(defaultAddOnAsset())` runs on first
  start: this becomes two calls. `installDefaultIfMissing` for nav sounds, which installs and
  leaves it enabled. Then the same call for `youtubeSkip`, followed by
  `Addons.setEnabled("youtubeSkip", false)`. `installDefaultIfMissing`
  (`addonHandler.py:749-776`) already writes a `.installed-<name>` marker so a removed add-on does
  not come back, and it returns `"installed"` only the first time, which is the moment to disable
  it. That needs one small method in `Addons.java` next to `installDefault` (`:228-232`), because
  today there is no "install it but leave it off" path.
- `AddonStoreActivity.showLibrary()` (`AddonStoreActivity.java:189-247`) reads
  `addonLibrary/library.json` and offers the entries in a multi-choice dialog with "Install all".
  With one entry it still works; the comment at `:189` ("About 20 add-ons are packed in the app's
  assets") becomes false and the "Install all" button becomes pointless, so both go.

**What has to change for the library to be legitimately small.**

- `tests/test_addon_library.py` checks that every entry in `library.json` has a file, that the
  file's SHA-256 matches the recorded hash, that the licence and source are recorded, that nothing
  is listed twice, that nothing on disk is unlisted, and that every bundle has a row in
  `NOTICE.md`. It needs no code change: it passes as soon as the index, the disk and `NOTICE.md`
  agree with each other. It is the check that keeps the library honest, so it stays.
- `tests/test_v30_upgrades.py:156-158` installs five bundles straight out of that folder
  (navSounds, batteryChime, dayOfTheWeek, clock, wikiFusion). Four of those leave, so the test has
  to take them from somewhere else: either a small fixture folder of its own, or the repository
  the add-ons are moving to, fetched at test time. navSounds stays where it is.
- `tools/emulator-addon-check.sh:21` installs `navSounds.nvda-addon`, and the debug door copies it
  out of `addonLibrary/` (`DebugTrampoline.java:107-110`). Both keep working as long as nav sounds
  stays in that folder. If it ever moves to `assets/addons/`, the door's path has to move with it.
- `AddonStoreActivity.installFromLibrary` (`:240`) copies `addonLibrary/<file>`. Unaffected.
- Nothing else reads the folder: `library.json` is a plain asset read, and no Python touches it.

**Cost: S.** Risk: low, but it touches the first run, so the emulator's install check is what proves
it.

## 2. The second catalogue, baked in

**What changes.**

- `storeClient.py:20` has one `BASE_URL` (`https://nvaccess.org/addonStore`). It becomes a list of
  two: NV Access's, and the owner's repository. The catalogue fetch (`loadCatalogue`, `:200`), the six-hour cache
  (`CACHE_SECONDS`, `:24`) and the offline copy each need to work per source, and every entry needs
  the source it came from attached so a person can be told where an add-on came from.
- `search` (`storeClient.py:252-304`) already filters by channel, text and compatibility, and
  `checkUpdates` (`:382`) compares installed versions with the catalogue. Both
  work on the merged list unchanged once the entries carry their source.
- `OnlineAddonsActivity` gets a source column or a source filter in the result rows; nothing else
  in the screen changes.
- Verification stays as it is: HTTPS only with redirects refused, SHA-256 against the catalogue
  entry (`storeClient.py` already does both), no signatures.
- New, and not optional: a generator that builds the repository's catalogue file from the bundles
  in it, in the shape NV Access uses (id, display name, publisher, version, channel, download URL,
  sha256, homepage). Without it the catalogue and the files drift apart, and a drifted catalogue is
  a failed install for a blind person with no way to see why. It belongs in that repository, run in
  its CI.

**Cost: M.** Risk: moderate, and it is all about failure messages. A second source that is down, or
a catalogue that cannot be read, must not make the first source look empty.

## 3. An update a person hears about, and a download that survives

**What changes.**

- The check moves from `MainActivity.maybeCheckForUpdates()` (`MainActivity.java:74-103`) into
  `NvidiatorService`, which runs when the app is closed. Same `Updater.check`, same `LaunchGate`
  six-hour rule, run when the service connects and again on a handler. `showUpdate`
  (`MainActivity.java:105-121`) keeps its button for a person who is in the app.
- A notification channel for updates, and a post/update/cancel helper. The pattern already exists
  in the app: `CrashLog.java:232-250` creates a channel and posts; `POST_NOTIFICATIONS` is already
  declared (`AndroidManifest.xml:20`). The notification says the version and the channel, because
  the launcher name no longer does.
- The download moves out of `UpdateActivity.download()` (`UpdateActivity.java:145-170`) into a
  foreground service, with a progress notification and a "downloaded, tap to install" state whose
  action fires the same `ACTION_VIEW` intent `UpdateActivity.install` fires today (`:277-306`).
  `UpdateActivity` then shows the service's state rather than owning the thread. The manifest needs
  the service with `foregroundServiceType="dataSync"` for Android 14.
- The patch path (`tryPatch`, `UpdateActivity.java:172-241`) and the signature check
  (`sameSignature`, `:214`) stay as they are and move with the download.
- The final tap stays Android's: the package installer, every time.

**Cost: M.** Risk: moderate. A background check that runs when it should not is a battery
complaint, and a foreground service with the wrong type is a crash on Android 14.

## 4. Separation inside the app

**What changes.**

- The launcher label stays `app_name` (`strings.xml:11`).
- The version already appears on the update screen (`UpdateActivity.java:45`) and in the About
  screen; the new update notification carries it too. Nothing new here beyond that.
- The old-package notice: a `PackageManager` lookup for `com.irondonkey.nvidiator`, a preference so
  it is said once, and a line on the main screen and in the spoken startup that names it. The app
  already declares `QUERY_ALL_PACKAGES` (`AndroidManifest.xml:14`), so the lookup needs no new
  permission. This is a small new method, not a new screen.

**Cost: S.** Risk: low, but it must be said once and not again, or it becomes nagging.

## 5. The rotor, and long press

The rotor comes last: Android has nothing like it, TalkBack builds its own, and it is a navigation
model rather than a gesture, so it should be designed once the rest is settled. Long press is on
hold until the tester's answer arrives; the mechanism already exists (`Fingers.java:267`,
`NvidiatorService.java:2470`), so the work may be one spoken refusal rather than a feature.

## Order, and what can land on its own

| # | Work | Cost | Independent? | Risk |
| --- | --- | --- | --- | --- |
| 1 | Bundling: two in, 22 out | S | yes, ships alone | low |
| 2 | Old-package notice | S | yes | low |
| 3 | Check in the service, notification | M | yes | moderate: battery |
| 4 | Foreground download service | M | with 3 | moderate: Android 14 service types |
| 5 | Second catalogue and its repository | M | needs 1 first | moderate: failure messages |
| 6 | Rotor | L | yes, but last | moderate: touches every screen |
| 7 | Long press | ? | blocked on the tester | unknown |

1 and 2 are small and touch nothing else. 3 and 4 are one story and should ship together. 5 cannot
start until the 22 add-ons actually live in the repository, which is 1.

## Out of scope, and removed from the earlier draft

- Publisher signatures, key pinning, Ed25519, and the policy question about grandfathering NV Access.
- A general add-a-source feature, its warnings, and the trust model for a catalogue a person adds.
- The open question of whether the bundled library stays or goes: it is decided, two stay and 22 go.
- Renaming the app to carry the channel in its label: the name stays Nvidiator.
- One screen that shows what needs updating across two installs: the old-package notice replaces it,
  because Android gives an app no way to update another package.
- Long press design, until the tester's answer.

## What is still open

The tester's long press report, and the repository the 22 add-ons move to: its name, its licence
file, and whether its catalogue is generated at release time or committed.
