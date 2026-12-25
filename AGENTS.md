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
`Co-authored-by`, no `Generated-by`, no tool attribution in the message or the author field.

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

## Accessibility features stay in

Accessibility features are not clutter. The YouTube auto-clicker stays, because it helps blind
users, not by accident. Removing one needs a reason about the people who use it, not about tidiness.

## GitHub Releases is the channel

The Play Store is deferred. GitHub Releases is the distribution channel for now, and the build must
not be shaped around a store that is not in scope.

## Third-party code is a submodule, never vendored

Reference trees and other people's source live as submodules under `references/`. Do not vendor
them into the tree, and do not add a fourth without asking.
