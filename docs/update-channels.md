# Update channels, and the version scheme that makes them work

The app updates itself from GitHub Releases. There are four paths, and which one an install
follows is decided by the version it is running, not by a setting and not by a choice at check
time. A beta build only ever sees beta and stable builds; a stable build only sees stable ones.
That rule is only worth anything if the version string carries the channel, so the version
string does, and the release tags carry it too.

This document is the contract between `build.gradle`, the release workflow and
`src/main/python/nvidiator/updateClient.py`. All three have to agree, and CI checks two of the
three against each other.

## The version string

```
MAJOR.MINOR.PATCH[-CHANNEL.N][+build.N]
```

| Part | Meaning | Example |
| --- | --- | --- |
| `MAJOR.MINOR.PATCH` | The version a person reads. | `0.3.0` |
| `-CHANNEL.N` | Optional prerelease part: which channel this build belongs to, and its number within that version. | `-beta.2` |
| `+build.N` | Build metadata: which build of that version this is. It never changes the order of two versions; it is the tiebreak between two builds of the same version. | `+build.7` |

No prerelease part means **stable**. The marker decides the channel:

The label the app announces, `app_version_label` in `strings.xml`, is the version and the build
number only ("0.2.1 build 8"). It does not say "pre-release": whether a build is a pre-release
is decided by the release flag and the tag, and a label that repeats it goes stale the moment a
build is published differently from the way it was expected to be.

A patch on a build keeps the name of the build it patches and adds the patch number: build 9 patch 2
is announced as "0.2.1 build 9 patch 2". Its `versionName` still carries a new build number
(`0.2.1+build.10`), because the number is the only part the update check compares: `0.2.1+build.9.2`
is read as build 9 by the comparison inside a phone on build 9, so it would never be offered to the
people the patch is for. The label and `versionName` are therefore allowed to differ in that one way,
and the walkthrough check compares the page a new tester reads against the label, which is the name a
person is actually told.

| Marker | Channel | Who follows it | Signing key | Update path |
| --- | --- | --- | --- | --- |
| none | stable | stable, rc, beta, dev | `ANDROID_KEYSTORE_BASE64_STABLE` | `<host>/stable/` |
| `-rc.N`, `-alpha.N`, any other tag | rc | rc, stable | `ANDROID_KEYSTORE_BASE64_RC` | `<host>/rc/` |
| `-beta.N` | beta | beta, rc, stable | `ANDROID_KEYSTORE_BASE64_BETA` | `<host>/beta/` |
| `-dev.N` | dev | dev, beta, rc, stable | `ANDROID_KEYSTORE_BASE64_DEV` | `<host>/dev/` |

**Each channel has its own APK signing key.** The owner asked for it on 25 December 2026, for the
reason the keys are worth having: a key is an app's identity to Android, so a build signed with
another channel's key cannot install over it, which keeps a dev build off a stable install and a
stable build from overwriting a dev one. The cost is the same fact seen from the other side, and it
is part of the decision rather than a surprise: **moving between channels is an uninstall and a fresh
install**, never an in-app update, and the announcements say so. `tools/make_keystores.py` makes the
four keys once, each with its own alias and password, and `docs/BUILD.md` says what has to be backed
up and what losing one costs.

Which key signed a build is a fact to read off the build, not a thing to assume from the workflow
that made it: `python3 tools/apk_certificate.py <apk>` prints the SHA-256 fingerprint of every
certificate in it, in the form `keytool -list` prints, so the fingerprint of the APK and of the
channel's keystore can be compared directly. The builds here carry no `META-INF/*.RSA` at all, so it
reads the v2/v3 APK Signing Block, and it fails rather than printing nothing when it finds no
signature - silence read as a pass is how a debug-signed build gets published as a release.

The update path is decided by the version: the workflow signs with the key of the channel in
`versionName`, and the app reads `<host>/<its own channel>/manifest.json` and nothing else. A build on
one channel cannot install over a build on another, and a stable install cannot be offered a dev build
even by mistake. The patch host base is `https://ttbot.cinovasoft.com/nvidiator-updates`.

GitHub exposes one boolean - pre-release yes or no - and there are four channels, so the flag is not
where a build's channel comes from. **The version marker decides the channel**, because that is what
the app reads and what the signing key belongs to.

The flag has two jobs, and neither of them is a gate on who receives a build:

- it decides how a release is worded when it is announced; and
- it supplies a channel for a release whose tag carries no marker of its own, which is what lets a
  candidate be announced as a release candidate rather than as a full release.

It must not gate receipt. Every release here is published as a pre-release unless stated otherwise,
so if the flag decided who was offered a build, nothing would ever reach a stable install and the
stable channel would be a channel nobody could receive.

An install on a channel accepts a release from that channel or any quieter one, and never one above
it:

| This install | Is offered |
| --- | --- |
| stable `0.2.1` | stable |
| pre-release `0.3.0-rc.1` | pre-release, stable |
| beta `0.3.0-beta.2` | beta, pre-release, stable |
| dev `0.3.0-dev.5` | dev, beta, pre-release, stable |

So a stable install takes a stable-line build published with the pre-release flag - it is a stable
build that GitHub is showing as a pre-release - and it refuses a dev build however that build is
flagged.

### Ordering

Two versions are compared the way semver says: the numbers first, then the prerelease part
(a prerelease sorts before the release it leads to, so `0.3.0-beta.2` is older than `0.3.0`).
Two builds of the same version are told apart by the build number, so `0.2.1+build.5` is newer
than `0.2.1+build.4` and a rebuild is offered as an update. `versionCode` still has to increase
with every build: it is what Android uses, and a build that installs over another must be a
later one.

## The release index on the host

The app asks the host first: `<host>/index.json`. It is the app's own file, so it answers the one
question that matters without GitHub at all, it can describe a build on a channel this install is
not on, and it says whether a build was published as a pre-release - which is a fact About needs
and GitHub's release list gives per release rather than per build.

```json
{
  "schema": 1,
  "updated": "2026-12-25T21:00:00Z",
  "builds": [
    {
      "version": "0.2.2-dev.1+build.1",
      "channel": "dev",
      "prerelease": true,
      "published": "2026-12-25T20:40:00Z",
      "apks": {
        "arm64-v8a": {"url": "https://.../dev/nvidiator-arm64-v8a.apk", "sha256": "...", "size": 120392503},
        "universal": {"url": "https://.../dev/nvidiator-universal.apk", "sha256": "...", "size": 120000000}
      }
    }
  ]
}
```

`channel` is the build's own channel; when it is missing the app reads it from the version marker,
which is the same rule as everywhere else. `prerelease` is carried and reported, and it never gates
receipt. The `url` of each APK is the release's own download path,
`https://github.com/<repo>/releases/download/<tag>/<asset>`, not a copy on the host: the APKs are
tens of MB and the host is small, and a release download is not the rate-limited `api.github.com`
the check used to fall back to.

**The `sha256` is a record, not a check.** It is written from the release asset's digest and carried
in the file, and nothing in the app verifies a downloaded APK against it: the download path checks
that the address is https and the size is under the cap, and then hands the file to the installer.
Until the app verifies it, the digest is there for a person or a script reading the index, and it
proves nothing on its own. Verifying the APK against it before the handoff is queued as an app
change for the next build, and this paragraph goes when it lands. `apks` is keyed by ABI, with `universal` as the fallback for a phone whose own ABI is not
listed; an entry with no APK for this phone is skipped rather than offered.

The order a check follows, and what each step means:

1. **The index.** If it answers, its answer is the answer - including "nothing newer", which ends
   the check. GitHub is not consulted after a host answer, so the host cannot be overruled.
2. **GitHub Releases**, when the index could not be read at all: no file, an error, an unreadable
   document, or no `builds` list.
3. **The check could not run.** Neither source answered, so the app says so and does not record the
   check as one that happened.

The index is not the patch manifest. `<host>/<channel>/manifest.json` lists patches between builds
and is read only after an update has been chosen; the index is what chooses it.

## The release tags

A release tag is `v` followed by the exact `versionName`, for example `v0.3.0-beta.2+build.7`.
Nothing else is a valid tag for the updater: the app reads the channel from the tag, so a tag
that does not carry the version would put a build on the wrong path. The publish job refuses a
tag that is not `v` + `versionName`, and derives the GitHub pre-release flag from the tag: a tag
whose channel is not stable is published with the flag, a stable tag without it, so the release
page and the app agree about what a build is. A dispatch can set the flag by hand for one release,
which is how a candidate on the stable version line is published; that is the one case where the
flag and the tag say different things, and the rule below is what the app does with it.

The release notes file is `docs/release-notes/<tag>.md`, as it already is.

### A release has to be newer than the one it replaces

The update check only offers a build newer than the one installed (`updateClient.isNewer`), so a
version that sorts older than one already on its channel is not a release at all: it publishes, it
reads fine on the release page, and it is offered to nobody. The publish job therefore compares the
version with the newest published release on the channel it will join, using the app's own
comparator, and refuses it with a message that names the release it would have sat under
(`tools/check_publish_version.py`). A draft does not count, and neither does a release on another
channel. The channel of the build being published is worked out once at the top of the publish job,
together with the pre-release flag, so the gate and the release itself cannot disagree about which
channel it is.

The tag itself is a second rule, and it is not per channel: a release tag is created once and never
reused, so a version whose tag is already published cannot be published again whatever it compares
with. The same gate checks that first and names the release already holding the tag, because the
alternative is `gh release create` failing on it with a raw error at the last step of the job.

This is written for a case that nearly shipped: a candidate on the `0.2.1` line was numbered
`0.2.1-rc.1+build.11`, and semver puts a prerelease before the release it leads to, so it sorted
below the `0.2.1+build.10` already on the `rc` channel. The answer is the next version number,
`0.2.2-rc.1+build.11`, which sorts above both. A patch keeps the label of the build it patches, but
its `versionName` still moves forward, for the same reason.

### What happens to the releases that already exist

`v0.2.1`, `v0.2.1+build.2`, `v0.2.1+build.3` and `v0.2.1+build.4` carry no channel marker, and all
four were published with the GitHub pre-release flag. Their marker is what counts, so they are
stable builds of `0.2.1`: a stable install is offered them, and nothing among them is newer than
`0.2.1+build.4`. The releases stay exactly as they are - tags are never rewritten - and the flag on
them now says only that GitHub shows them as pre-releases. `v0.2.1+build.6` is the first release
published with the flag on purpose, and it is a stable build for the same reason.

The first release that carries a marker starts the marker scheme. Anything published from `dev`
after this document lands should be tagged with the marker it belongs to; a candidate that must not
reach a stable install carries its marker in the version - `rc`, `beta` or `dev` - because that is
what keeps it away from them.

## What the app does

- **A check on launch, at most every six hours**, and a manual check in Help, About and the main
  screen. There is no polling and no nagging.
- **A check never says "up to date" without having looked.** The update client is Python, so a
  check asked for before the core is up has nothing to ask: it waits up to twenty seconds, says it
  is starting the core, and if the core never comes up it says the check could not run yet and asks
  the person to try again. Only a check that looked and found nothing newer may call the build
  current, and a check that could not run does not count as one for the six-hour launch interval.
  `UpdateAnswer` holds that rule, and the JVM tests check that a not-ready client can never produce
  an up-to-date result.
- **A skipped version stays skipped.** "Skip this version" remembers the version string, and a
  later one is offered again.
- **The APK for this phone is chosen by ABI**: the phone's own, else the universal build.
- **The download is HTTPS only and capped** at 200 MB. It lands in the app's cache.
- **Installing is the system installer's job.** The file is served to it over a private
  `content://` provider with a read grant for that one intent; the app cannot install anything
  itself, and Android asks the person to allow "install unknown apps" the first time.
- **A debug-signed build is marked as such** before the person taps install, because it cannot
  be installed over a signed one and they would have to uninstall first.

## Updates by patch

An update is normally a patch against the build that is installed, a few MB instead of the whole
APK, rebuilt on the phone and checked against the published file before anything is installed. The
manifest it reads is published beside the releases, and any doubt at all - no patch for this build, a
checksum that does not match, a signature that is not this app's - falls back to the full download.
`docs/patch-updates.md` is the whole of it.

One thing blocks patches from being useful today, and it is not the patch code: every build is
debug-signed with a key made fresh on the build machine, so no build can install over the previous
one, and a patch has nothing to apply itself to. The keys are decided - one per channel - and
`tools/make_keystores.py` makes them; `docs/BUILD.md` says what to back up. Until the four exist as
repository secrets, an update is still uninstall, install, set the app up again. The first build
signed with a channel's key is the last one that needs an uninstall: after that, updates and patches
replace it in place.

## Reporting a bug, and the ingest key

Report a bug and Send feedback post to the tracker bot's ingest door
(`https://ttbot.cinovasoft.com/ttbot/ingest`) with the project's key in an `x-ingest-key`
header. A bug report carries the app version, build number, Android version, device model and
the screen it was opened from. Feedback carries the person's own words and no context at all;
`reportClient.buildPayload` drops a context for feedback rather than trusting the screen to.

### The files that go with a report

A report can carry three files besides its own text: the speech history, the app log and the crash
log. All three boxes are ticked to begin with and each can be unticked. The report is filed first
and the files follow it, one PUT each to `<host>/ttbot/attachments/<REF>/<name>`, so a file that
fails to upload cannot lose the report: the trimmed text is already in the body.

- **The speech history is other people's content.** Nvidiator reads notifications aloud, so its
  speech history can hold a bank message or a one-time code. A report carries the most recent 200
  lines, the box on the screen says so, and the file begins with a line saying that a line beginning
  with an app's name was read from that app rather than typed into Nvidiator.
- **The person can see exactly what will be sent** before sending it: "Preview what will be
  attached" shows the same text the uploader will put in each file, not a summary of it.
- **And they can trim it.** Each ticked file opens in an editor of its own, and what they leave is
  what uploads, byte for byte. A file they trim carries a first line saying a person trimmed it and
  how much of what they were shown they kept, so nobody reads an edited log as the whole one; a file
  trimmed to nothing is not uploaded at all and the screen says it was not attached; and a file they
  never open goes exactly as it would have, because looking is not required. The hash of the exact
  text handed to the uploader is taken before the call and compared with the hash the client reports
  for the bytes it put on the wire, so text that changed on the way out is caught rather than
  assumed not to.
- **Nothing is trimmed without saying so.** The inline body is trimmed to the door's 8,000-character
  limit and says how much it kept. An uploaded file is capped at 1,000,000 bytes; a log longer than
  that is cut to its most recent part and the file's first line says what was cut and out of how
  much. An empty log is not uploaded at all rather than sent as an empty body.
- **The cap is measured, not assumed.** Probing the deployed door on 26 December 2026 found a 502
  from the proxy above about a megabyte, and the cause was not size: the client sends
  "Expect: 100-continue" once a body passes 1 MB, and the door answered HTTP/1.0 and read only
  Content-Length, so the two deadlocked. The door now reads the body to the end in any encoding and
  answers 413 above 5 MB in all three styles, proved with a real token. The app still caps a file at
  1,000,000 bytes for this build - well above what a 200-line speech log, an app log or a crash file
  needs - and nothing should ride on a limit that has not yet carried a real upload from a phone.
  Lifting it once one has is one number in ReportAttachments.

**The key is a public identifier, and it is treated as one.** It is in every APK, so anyone can
extract it; its rate limits at the door are the defence, not its secrecy. A relay on the server
would not change that: an unauthenticated relay is the same door reached by URL instead of by
key, so it buys only rotation without a release, at the cost of another service to run. What it
does buy is kept anyway, at no cost:

- The key is **not in the source tree**. `build.gradle` reads it from the `NVDA_INGEST_KEY`
  environment variable (CI takes it from a repository secret) or from `ingest.key` in
  `local.properties`. Replacing it is a settings change, not a code change.
- The app **never logs it** and never shows it.
- If it leaks, the door can **revoke it server-side at once** and a new secret ships in the next
  build, so the spam window closes before everyone has updated.

A build with no key still runs; it says so when a report is sent, rather than failing silently.
CI builds with `-PrequireIngest`, so a release cannot be built without one.
