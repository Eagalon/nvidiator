# Rules for working in this repository

These are the house rules. They apply to anyone working here, human or agent. Each one is a single
rule under its own heading, so a rule can be changed without rewriting the file. They are not
history and not suggestions; where a rule and a habit disagree, the rule wins.

## Work happens on dev

Do the work on `dev`. Pull requests target `dev`, because CI builds `dev`. `main` carries only what
has been deliberately put there, and nothing lands on it by accident or by default.

## Nothing is published without an explicit word

Publishing a release requires the owner's explicit approval, every time. Approval for one release
is not approval for the next. Every release is a pre-release candidate.

Every release is published **as a pre-release**. A normal release needs the owner's word for that
release, in so many words: "publish the next build" is not it, and neither is a reason that sounds
like it implies one. The flag is not cosmetic - a flagged release is offered only to installs that
follow pre-releases, so it decides who can update, and that is his decision every time. Build 8 was
published as a normal release on the reasoning that it would then reach the people on build 7. It
did, and it was still wrong: it changed the channel without his word.

Where the gate is enforced today: a release that is flagged pre-release and sits on the stable
version line gets no manifest or patch in `/stable/`, so a stable install is offered nothing until
it is promoted (see "Build and publish update patches" in `.github/workflows/android.yml`). The
app-side rule, a stable install refusing a flagged release on receipt, is the next release's first
change.

### The version number is confirmed with him before every publish

He said it plainly on 25 December 2026: "ask me before publishing and confirm the version number
with me first". So the version and the label are put to him and answered before a publish is
dispatched, every time, however obvious the number looks and whoever proposed it. A version he has
not confirmed is a version that does not go out. This is not a formality: a publish was dispatched
at a number he then corrected, and only the version gate catching a stale label stopped it.

When the number is confirmed, check it sorts after the newest release on the channel it will join
(`tools/check_publish_version.py`) before building anything on it. On the 0.2.1 line a prerelease
marker cannot be used at all - every `0.2.1-rc.N` sorts below `0.2.1` - so a candidate there has to
carry a higher build number and no marker.

## Open pull requests are counted from the API

Enumerate open pull requests by number, from the API, never from a rendered page. A rendered
`pulls?q=is:pr+is:open` page showed one open pull request while the API showed three on the morning
of 25 December 2026, and two real pull requests were missed and reported as absent because of it.
State which source a list came from.

## No credentials are added to the owner's account

An agent does not add credentials to the owner's account - no deploy key, no SSH key, no token, no
app password - by any route, including driving the browser with a password that is already stored.
Two deploy keys were added to this repository that way on 23 December 2026, and he removed both. If
a push route is needed, ask; the owner decides.

## Publishing is manual only

The publish job runs only from `workflow_dispatch` with the publish box ticked. It must be
incapable of firing on a push, on a tag, on a schedule or on a pull request. If a change would give
publishing another route, the change is wrong.

## No version bumps for rebuilds

A rebuild of the same version is not a new version. Use semver build metadata: `versionName`
`0.2.1+build.2`, and increment `versionCode` so the build still installs as an upgrade. A new
number is the owner's decision, not a side effect of a rebuild.

## Release notes say what breaks

Release notes must state plainly when the previous build cannot be installed over and has to be
uninstalled first, and why. They must say what was not verified, and never claim a fix that was not
verified.

## Read the open issues before a release

Before a release, read the open issues and fix what is real. An issue that is real and left open
must be answered in the notes, not ignored.

## Commits carry the owner's name only

Commits are authored by the repository owner. No agent, tool or co-author trailers, no
`Co-authored-by`, no `Generated-by`, no tool attribution in the message or the author field. This is
about agents and tools, not about people: someone else's commit is brought in unchanged, with their
name in its author field, and this rule never justifies replacing it.

## The original contributor is always credited

He drew the line on 25 December 2026: "always credit the original contributer, that is the line I
wont cross." So a contribution is credited by name in two places: on the pull request, when it is
taken in or closed, and in the release notes for the build it ships in. Where the contributor's
authorship exists in the commit, it is preserved there as well: their commit is brought in
unchanged, with its author intact, and our own fixes go in a separate commit.

The case that prompted the rule is why the written credit is not optional. Four pull requests from
James-NelsonDev's fork carried the owner's own author identity in their commits, so bringing them in
preserved nothing of the contributor's, and the credit on the pull request and in the release notes
was the only record that the work was his.

## A check that picks a file names the one it needs

A script that picks a file by pattern names the file it needs, fails when it is not there, and prints
which file it used. It does not take the first match, and it does not fall back to a looser pattern:
a fallback turns a missing file into a wrong one and a wrong file into a green run. On 25 December
2026 the emulator's update check took the first of two x86_64 APKs in the artifact, served the
release-signed one to a debug install, and went red with "the APK is signed for another channel" - a
run that measured a different file from the one it was written for, in the same hour the app's own
signature check was being praised for catching exactly that.

## Documentation lives in the repo

Documentation lives in the repo and moves in the same commit as the change it describes.
`docs/production-plan.md` is the record of what is planned and what is done. Nothing important is
left in a conversation, a chat log or a task description.

## A release is recorded in the changelog

Every published build gets an entry in `CHANGELOG.md` at the root, newest first, in Keep a Changelog
form: the version, the date, and the changes as a person using the app would describe them. Write it
in the commit that sets the version, before the tag, and say plainly there when a build was
withdrawn or never published. The README's "Latest changes" section is generated from the top of
that file by `tools/changelog.py --write` and is never edited by hand. `tools/changelog.py --check`
runs in CI on every push and in the publish job with the tag it is about to create, so a version
with no entry, or a README section that has drifted from the changelog, fails the build and refuses
the release.

## A fix needs a test that fails before it

A fix is not reported as done without a test that fails on the old code and passes on the new. If a
behaviour genuinely cannot be tested without a device, say so where the test would have gone, and
say what the test would have checked.

## The walkthrough names the build it describes

`docs/getting-started.md` is the page a new tester reads first, and it says which build it
describes. `tools/check_version.py --walkthrough` fails the build, and refuses the release, when
that page names a different build from the one in `build.gradle`. Naming the build is the half a
check can do; the other half is the pass over what is new, and the failure message asks for it. A
release that leaves the walkthrough describing the build before it sends a new tester to
instructions that are not what the app does.

## Verified means verified on the thing that matters

Nothing is described as verified unless it was verified on the thing that matters: a device for
device behaviour, CI for CI behaviour, the real tool for a tool's behaviour. State what was not
verified rather than implying it was.

## Every channel has its own key, its own update path, and its own words

There are four channels - `stable`, `rc`, `beta`, `dev` - and a build belongs to exactly one of them.

- **The version decides the channel.** The prerelease part of `versionName` is the channel: `-rc.1`,
  `-beta.2`, `-dev.3`, and no marker means stable. It is baked into the build and read at runtime
  (`Updater.channel()` and `channelOf()`); there is no setting, and nothing may offer a way to
  choose it at check time. A build only ever sees releases from its own channel and quieter ones.
- **Each channel has its own APK signing key. This is decided; do not reopen it.** The owner asked
  for it on 25 December 2026 for the reason the keys exist: a key is an app's identity to Android, so
  no build of one channel can install over a build of another, and a dev build cannot land on a
  stable install even by accident. The cost is on the record and is part of the decision: moving
  between channels is an uninstall and a fresh install, never an in-app update, and every
  announcement says so. `tools/make_keystores.py` makes the four keys once, with a distinct alias and
  password each; `docs/BUILD.md` says what has to be backed up and what losing one costs. A channel
  with its own key never falls back to another channel's, because that would be the very install the
  keys prevent; the unsuffixed `ANDROID_KEYSTORE_BASE64` is only for a repository that has no
  per-channel key yet. What must stay: the app checks the signing certificate before it offers an APK
  to the installer, and a build signed by a different certificate is refused with a plain message
  rather than failing inside the installer.
- **One update path per channel.** Patches and the manifest live under
  `<host>/nvidiator-updates/<channel>/`, and an install reads only its own channel's path. Nothing
  falls back to another channel's manifest.
- **The GitHub pre-release flag is a fallback, not the source.** It has two values and there are
  four channels, so it cannot name one. It is what puts a candidate build on the `rc` channel when
  the version carries no marker of its own. **When the flag and the version disagree, the version
  wins**, because it is what the app reads and what the signing key belongs to; then the flag on the
  release is corrected rather than worked around.
- **A release is newer than what it replaces, and the publish job checks.** The update check only
  offers a build newer than the one installed, so a version that sorts older than one already on its
  channel would publish and reach nobody. `tools/check_publish_version.py` compares the version with
  the newest release on the same channel, using the app's own comparator, and refuses it with a
  message naming the release it would have sat under. Semver puts a prerelease before the release it
  leads to, so a candidate carries the next version number: `0.2.2-rc.1` sorts after `0.2.1`, while
  `0.2.1-rc.1` sorts before it.
- **The announcement is ours, not the bot's.** `docs/release-announcement-template.md` is the
  wording, `tools/announcement.py` fills it from the channel and the release notes, and the publish
  job writes the result into the release body between the tracker's `<!-- tracker:announce -->`
  markers. The tracker is repo-agnostic and posts what it finds there verbatim. Every announcement
  must name the channel the release belongs to and say that the app offers that channel's updates
  itself, so a person never has to work out which build they are on.

## Accessibility features stay in

Accessibility features are not clutter. The YouTube auto-clicker stays, because it helps blind
users, not by accident. Removing one needs a reason about the people who use it, not about tidiness.

## GitHub Releases is the channel

The Play Store is deferred. GitHub Releases is the distribution channel for now, and the build must
not be shaped around a store that is not in scope.

## Third-party code is a submodule, never vendored

Reference trees and other people's source live as submodules under `references/`. Do not vendor
them into the tree, and do not add a fourth without asking.
