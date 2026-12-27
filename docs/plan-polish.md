# Plan: what comes after 0.2.2

Five things, in one order, with what each costs and where the risk sits. Written to be said yes or
no to. Nothing here is built yet.

Effort is relative: S is a day's worth of work and thinking, M is a few, L is a week or more of
careful work with real design in it. No dates.

Two premises in the brief were wrong, and both change the work, so they come first.

## What is already there

**Updates.** `MainActivity.maybeCheckForUpdates` asks on launch, at most once every six hours, and
retries in twenty minutes when the check could not run (`LaunchGate`). `UpdateActivity` offers the
version, tries a patch first, falls back to the full APK, verifies the signature against the running
app, and hands the file to Android's package installer (`UpdateActivity.download`, `install`). The
channel is worked out from the installed version (`Updater.channel`), each channel has its own
signing key, and `docs/update-channels.md` is the contract.

**Add-ons.** There is already an Add-on Store. `src/main/python/nvidiator/storeClient.py` reads NV
Access's own catalogue (`https://nvaccess.org/addonStore/<language>/all/latest.json`), keeps a copy
for offline use, searches and filters it, and verifies each package's SHA-256 against the catalogue
before anything is installed. `OnlineAddonsActivity` is the search screen with a "check for updates"
button; `AddonStoreActivity` lists installed add-ons, installs from a file, and browses the bundled
library. Install, remove, enable and disable already work (`src/main/python/addonHandler.py`:
`installBundle`, `setEnabled`, `remove`, `installDefaultIfMissing`).

**Long press already exists.** `Fingers` turns a one-finger tap-and-hold into `longClick()`, and
`NvidiatorService` runs `performLongClickAndStartDrag()` on the focused node. What the tester asked
for is therefore not the mechanism; it is something about when or where it applies, and that needs
one question answered before it can be sized (see the end).

### Premise 1: more than nav sounds ships inside the APK

`src/main/assets/addonLibrary` holds **24 add-ons and a catalogue** (`library.json`, with name,
version, author, licence, source URL and sha256 for each), about 41 MB. They are offered as an
offline library on the store screen. The one add-on installed automatically on a new phone is
**not** nav sounds: `NvidiatorService.defaultAddOnAsset()` installs `addons/youtubeSkip.nvda-addon`.
nav sounds is only installed by the emulator check.

So the bundling question is bigger than the brief assumed: 41 MB of the APK is a library that
duplicates what the online catalogue can deliver, and the add-on that installs by itself is a
different one from the one the brief names.

### Premise 2: the catalogue already points at GitHub

NV Access's catalogue entries carry a download URL, and for most add-ons that URL is a GitHub
release asset. The users who said "host it on GitHub and download from there" are describing what
already happens for the files. What does not exist is a way to point the app at a catalogue or a
package that NV Access does not list, and there are no signatures anywhere in the chain.

## 1. An update you can hear about, and a download that survives

**The gap.** The offer lives on the main screen of an app that has to be open to see it, and the
download is a plain thread inside `UpdateActivity`, so leaving the screen leaves the download
running with nothing showing it and no way back to it.

**The design.**

- Move the launch check out of `MainActivity` and into the accessibility service, which is the
  process that is actually alive when the app is closed. It keeps the same six-hour gate, and it
  runs the check when the service starts and when the gate allows. Nothing new is trusted: the
  same `Updater.check` runs the same code.
- When a check finds a newer build for this channel, post a notification on a channel of its own
  ("Updates"), titled with the version and the channel ("Nvidator dev, version 0.2.3 is available").
  Tapping it opens `UpdateActivity`. The existing `POST_NOTIFICATIONS` permission is already
  declared, and the app already posts notifications for crash reports and the service, so the
  machinery exists.
- Move the download into a foreground service with a progress notification, so it survives the
  screen being left, the app being backgrounded, and the activity being destroyed. When it
  finishes, the notification becomes "Downloaded, tap to install" and the tap fires the same
  `ACTION_VIEW` install intent that `UpdateActivity.install` fires today.
- One notification per state, not a stream: available, downloading with a percentage, downloaded,
  failed with the reason.

**What Android will not allow.** There is no silent install. Without device-owner or a system
signature, an app cannot install a package without the person confirming it in Android's own
installer, and an accessibility service gets no exemption. The last tap is always theirs. The plan
promises a download that finishes on its own and an install that is one tap away; it does not
promise an update that installs itself overnight.

**Cost: M.** The check move and the notification are small. The foreground service, its progress,
and not regressing the patch path are the bulk. Risk is moderate: a background check that runs
forever is a battery complaint, so the gate has to stay honest, and a foreground service needs the
right notification type on Android 14 or it is refused.

## 2. The Add-on Store, with a trust model

The store already reads NV Access's catalogue and verifies hashes. What is missing is where a
third-party add-on can come from, and what "verified" means beyond "the catalogue said this hash".

**Where the catalogue lives.** Keep NV Access's catalogue as the default source, and add a source
list: a screen where a person can add another catalogue by URL. A catalogue is a JSON document with
the same shape NV Access uses (id, display name, publisher, version, channel, minimum NVDA
version, download URL, sha256, homepage), so an existing catalogue works unchanged and an add-on
published on GitHub can be listed by whoever publishes it, in a repository of its own.

**What an entry holds.** id, display name, publisher, version, channel, minimum and last tested NVDA
version, download URL, sha256, homepage, source URL, and optionally a publisher key and a signature.

**How an add-on is verified before it is installed.** Three layers, each cheap:

1. HTTPS only, with redirects refused when they leave HTTPS (`storeClient` already does this).
2. SHA-256 of the downloaded bytes against the catalogue entry (already done). This proves the file
   is the one the catalogue lists, and nothing about who wrote the catalogue.
3. A signature, for any source that provides one: a detached Ed25519 signature over the package
   bytes, with the publisher's public key in the catalogue entry. The first time a key is seen for
   an add-on id it is pinned; a later version signed by a different key is refused and the person
   is told, in the same words NVDA uses for a changed certificate. This is the layer that stops a
   compromised catalogue, or a catalogue that a stranger talked them into adding, from silently
   replacing an add-on with something else.

**What that means honestly.** NV Access's catalogue has no signatures today. If signatures are
required, every existing add-on fails until its publisher signs, which is not acceptable. So
signatures are required for catalogues that are not NV Access's, and optional but pinned for
entries that offer one. That is a policy decision for the owner, not for me (see the end).

**Install, update, remove, enable, disable.** Install, remove, enable and disable already exist and
need no new design. Update becomes: the store's existing "check for updates" compares installed
versions with the catalogue for that add-on's own channel, offers the newer one, and installs it
with the same verification. What is missing today is a way to see an update for an add-on that is
installed but disabled, which is a small fix.

**What happens to installed add-ons when the app updates.** They live in the app's data directory
and survive an app update untouched, which is already the case. What is worth adding is a check
after an app update: load every installed add-on, and disable with a spoken reason any that failed
(`Addons.restart` already returns the ones that were turned off). That is the behaviour a person
expects and it is nearly free.

**Cost: L.** The signature design and its pinning are the careful part, and the source list has a
long tail of failure messages that a blind person has to be able to act on. Risk is high and it is
not technical: an add-on store that installs unsigned code from an arbitrary URL is a way to get
malware onto a blind person's phone. This is the one piece where doing less is safer than doing
more.

## 3. Bundling

Facts first: 41 MB of the APK is 24 add-ons, and the add-on installed on a new phone is
`youtubeSkip`, not nav sounds.

**If the library stays:** first run is unchanged and offline, and the store screen has a "bundled"
section that is really a second, frozen catalogue. The cost is APK size and staleness: those 24
add-ons never update unless the person updates them through the store, and the versions in the APK
are whatever was current on the day of the build.

**If it goes:** the APK drops by about 41 MB, every add-on comes from the catalogue with its own
version and its own updates, and first run on a phone with no network has no add-ons to offer.
Which is not a real loss for an add-on, but it is a change of story.

**Recommendation, to be decided by the owner:** once the store can add a source and verify a
signature, drop the library from the APK and keep the two add-ons that make the app work as it does
on day one (`youtubeSkip`, which is installed today, and nav sounds if it is meant to be the
default) installed from the catalogue on first run or bundled as the only two assets. That is a
size win and it removes a second, stale catalogue.

## 4. One update story

**The assumption in the brief, and why the code does not support it.** Two builds of this port
cannot be installed at once. Every build has the same package, `com.irondonkey.nvidiator.sidebyside`
(`build.gradle`, the `sidebyside` flavour), so installing one replaces the other, and a build signed
with a different key is refused outright. What the side-by-side package is for is something else: it
lets the port sit next to the **original** Nvidiator, the app the person may already use as their
screen reader (`docs/getting-started.md`: "Its package name is different from the original
Nvidiator, so it installs as a second app and leaves an existing Nvidiator alone").

So the arrangement that can confuse someone is two apps with the same name in the launcher: the
original Nvidiator and this port. Each has its own update path, its own signing key and its own
version, and this app's update check can only ever update itself. A person holding both cannot tell
from the launcher which is which, and a notification saying an update is available does not say
which app it is for.

**The design, which is the same whichever reading is right.**

- The port's own name carries its role and its channel: "Nvidiator side-by-side dev" as the
  launcher label, built from the version at build time, so no two icons read the same. The
  notification title uses the same words.
- The main screen says it once, near the top: "Nvidiator 0.2.2 dev.1 build 2, dev channel,
  side-by-side". `AboutActivity` and the update screen already say most of it; the main screen does
  not.
- Every update notification names the app and the channel: "Nvidiator side-by-side dev: version
  0.2.3 is available". The update screen already prints the channel line.
- Only the matching channel is ever offered, which is already true and is enforced in
  `updateClient` and by the per-channel signing keys.
- One place that shows what needs updating: within this install, the update screen is that place,
  and with the notification it reaches the person without opening the app. Across the original and
  the port there cannot be one place, because Android gives an app no way to update another
  package. What can be done is that each notification names its own app, so the pair describes
  itself.

**If the confusion was instead "which release am I on",** the version already answers it (`0.2.2
dev.1 build 2`), and the fix is the same main-screen line. If it was "the install failed", that is
the signing-key change on a debug-signed build, and the answer belongs in the release notes, not in
the app.

**Cost: S.** Label, one line on the main screen, notification wording. Risk: renaming the app
changes the label a person hears and the name in their launcher, so it needs the owner's yes, and
it should not be done twice.

## 5. Rotor, then long press

**Long press: S, and it may already be done.** The gesture exists and reaches the focused node. The
first step is one question to the tester: what did they press and what did they expect. If it is a
case where the node is not long-clickable, the answer is a spoken refusal, not a new gesture.

**Rotor: L.** Android has nothing like it; TalkBack builds its own (`Selector`) out of its own
navigation model. For Nvidiator the work is: a mode that a two-finger rotate or a swipe enters, an
ordered list of what a rotor can turn through (headings, links, form fields, check boxes, text
boxes, lists, tables, landmarks, and whatever else the tree offers), a rule for the order inside
each, speech that says which rotor position is selected and what moving to the next item found,
and the interaction with touch exploration, which currently owns every finger. It is a navigation
model, not a gesture, which is why it is the bigger piece and why it should not be done in a
hurry.

**Order between them:** long press first (it is a question and maybe a sentence of speech), rotor
after the update and store work is settled, because the rotor changes how every screen is
navigated and is much cheaper to design once the rest is not moving.

## Order, and what it costs

| # | Work | Cost | Risk |
| --- | --- | --- | --- |
| 1 | Update notification from the service, and a foreground download that survives | M | moderate: battery, foreground service rules |
| 2 | Channel named in the label, the main screen and the notification | S | low, but it renames the app |
| 3 | Bundling: decide, then shrink | S to M | low |
| 4 | Store: source list, signatures, pinning, post-update add-on check | L | high: this is the piece that can hurt someone |
| 5 | Long press: one question, then a small fix | S | low |
| 6 | Rotor | L | moderate: a new navigation model touches everything |

1 and 2 are the same story and should ship together. 4 should not start until 3 is decided, because
what ships in the APK decides how much the store has to do on first run.

## Decisions for the owner

1. **Signatures.** Require them for catalogues other than NV Access's, and pin them when offered?
   The alternative, hashes only, means anyone who can get a catalogue URL in front of a person can
   put any add-on on their phone. My recommendation is yes, with NV Access's catalogue grandfathered.
2. **The bundled library.** Drop the 41 MB library once the store can install from the catalogue, or
   keep it for offline first run? My recommendation is drop it, keep the two add-ons that make the
   first run work.
3. **The name, and what actually confused the person.** Put the role and the channel in the app's
   own label ("Nvidiator side-by-side dev"), so the original and the port are never the same word in
   a launcher or a notification? This is visible on every screen, so it needs his yes, and it needs
   his answer to which arrangement confused the person: two builds of this port cannot be installed
   at once, and the side-by-side package exists for the original Nvidiator.
4. **The tester's long press.** What did they press, and what did they expect to happen?
