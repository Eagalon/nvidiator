# Nvidiator

Nvidiator is an attempt to bring the NVDA screen reader experience to Android. It is still early, still rough in places, and very much a work in progress, but it already runs, it already speaks, and people are testing real builds on real phones. That is more than most experiments like this ever manage.

This is not an official NVDA project, and it is not a finished screen reader you should rely on as your only way of using your phone. Think of it as a candidate build that is being shaped in public, with testers reporting what breaks and each new build trying to fix a little more of it.

Just installed it? **[docs/getting-started.md](docs/getting-started.md)** is a walkthrough for a first-time user: what you land on, what each screen says, every gesture and key, and what to do when something goes wrong.

Building it yourself? **[docs/BUILD.md](docs/BUILD.md)** takes a clean machine to a debug build on a phone: what to install and at which versions, the exact commands, how to run the tests, and why a build from your machine will be debug-signed.

## How it began

Nvidiator started with Faiz, who built the first version of an NVDA port for Android with AI assistance from Sesame. That first version, shared with the group as the 7.4 source on 21 December 2026, was already surprisingly far along for something put together that way. Roughly half of the add-ons tried at the time worked. Synthesizer add-ons did not, which is probably the least surprising result in the whole project so far.

The same day, with Faiz giving permission for it, Eagalon set up a public repository for the project so the code would have a proper home instead of living in chat attachments. That mattered more than it might sound. Once the code was in a repo, builds could be published properly, bugs could be tracked, and other people could actually look at what they were installing.

Later that evening, the first pre-release build went out: version 0.2.1. It was a test build in the honest sense of the term, put in front of the group so people could install it, poke at it, and say what happened.

## The first round of feedback

Feedback came in quickly, and it was the useful kind. Two points stood out from the first version. The package name needed to change so Nvidiator could sit alongside an existing screen reader instead of fighting with it, because nobody sensible uninstalls their working screen reader to test an experimental one. And the main menu gesture was not opening reliably on some phones, with an extra second menu getting in the way.

Those two complaints say a lot about where the project was at that point. The core idea worked well enough that people were no longer asking whether it could run at all. They were asking about the everyday things: can I keep both installed, and can I open the menu when I need it.

## Build 2 and the side-by-side rebuild

On 22 December 2026, build 2 of the 0.2.1 line was published as another pre-release. Nothing about the version number moved. It was a candidate rebuild for testing, made to sit side by side with other installs, and because the debug signing signature had changed, anyone moving to it had to uninstall the previous build first. Annoying, but normal for a project at this stage, and better to say so plainly in the release notes than to let people find out from an install error.

## Build 6 and learning to report bugs

By 24 December 2026 the project had reached build 6, still on the 0.2.1 line and still flagged as a pre-release. That flag is deliberate. Only installs that follow pre-releases are offered these builds, so a phone on a stable build is left alone while testers who opted in get the new candidates.

The headline change in build 6 was not a flashy new feature. The Help section gained Report a bug and Send feedback options, and after sending one you are shown a ticket reference. That sounds small, but for a project that lives on tester reports it is a real step. A bug report you can refer back to is worth far more than a message in a busy group chat that scrolls away by morning.

## Where things stand

Nvidiator is at version 0.2.1, with candidate builds coming out as pre-releases while the rough edges are worked on. Some add-ons work and some do not. Synthesizer add-ons remain a known gap. Menu behaviour, package naming, and all the small things that decide whether a screen reader is pleasant or painful to live with are still being worked through, largely based on what testers report.

If you install a pre-release, expect problems, and please report them through the options in Help so they can be tracked properly. Say what phone you are on, what you were doing, and what you expected to happen. That kind of report is what moves a project like this forward.

## A note on expectations

A screen reader is not a toy app. People depend on it for everything, so the bar for calling something ready is rightly high, and Nvidiator is not claiming to clear that bar yet. What it is, so far, is a working start that a small group of people cared enough to build, publish, test, and keep improving in the open. Plenty of projects never get that far.

Keep your regular screen reader installed. Test Nvidiator alongside it. Report what you find. That is how this gets better.

## Latest changes

<!-- CHANGELOG:START - generated from CHANGELOG.md by tools/changelog.py --write; do not edit by hand -->

### 0.2.2 dev.1 build 7 - 2 January 2027
- **The update check has an index to read, so it stops being refused.** The app asks the update host for a small index before it asks GitHub anything, and nothing ever wrote that index, so every check ended at GitHub's public API - sixty requests an hour for the whole address - and answered "GitHub refused the update check for now" at busy moments.
- **About and the update screen say the channel the build was published on.** They worked it out from the version string, so a dev build published as a pre-release announced "Update channel: stable" and then explained a rule the build was not following.
- **Copy last phrase says nothing has been said yet, instead of blaming the clipboard.** With an empty speech history it said "There is no text on the clipboard", which sends a person to check a clipboard that was never involved.
- 4 more changes are in CHANGELOG.md.

### 0.2.2 dev.1 build 6 - 2 January 2027
- **The download is 36 MB smaller than build 5's again.** Build 5 began shipping the SpeechRecognition package so that add-ons importing it would load, and that package turned out to carry 43 MB of things an Android phone can never use: 38 MB of PocketSphinx models, whose decoder has no Android build in the Python package index this app builds from, and four flac binaries built for desktop Linux, macOS and Windows.
- **This is a dev build.** It is signed with the dev channel's key and carries a higher version number, so it replaces build 5 on a phone that already has it.
- **What was not verified on a device.** The emulator's speech-net and reader-guard checks still fail on this image for the device-admin reason, so those two were not exercised by this build's run either.

### 0.2.2 dev.1 build 5 - 2 January 2027
- **The ten Python packages the app bundles are pinned, so a build carries the versions that were tested.** Add-ons from the store import these, and a package the app does not ship turns an add-on off as a missing dependency.
- **Two messages that stayed in English now follow the phone's language.** The add-on removal error and the default report subject were built from literals rather than string resources, so a translated app still said them in English.
- **The translator's list keeps paragraph breaks.** Six of the app's strings are several paragraphs long, and the TSV flattened each onto one line; they now carry their breaks, so a translator sees the paragraphs the screen shows.
- 2 more changes are in CHANGELOG.md.

The full list, with the date of each build and what was not verified in it, is in [CHANGELOG.md](CHANGELOG.md).
<!-- CHANGELOG:END -->

## Where to go next

- **[docs/getting-started.md](docs/getting-started.md)** - the walkthrough for a new user: first
  install, first open, every screen, every gesture, and the ways out.
- **[docs/BUILD.md](docs/BUILD.md)** - building it, running the tests, and installing it beside
  the original Nvidiator.
- **[CHANGELOG.md](CHANGELOG.md)** - what changed in every build, back through the original
  author's releases.
- **[docs/update-channels.md](docs/update-channels.md)** - the version scheme, and which builds
  each install is offered.
- **[LICENSING.md](LICENSING.md)** - GPL version 3 or later, because every APK carries eSpeak NG
  alongside NVDA's own code, and what that means for redistribution.
- **[CONTRIBUTING.md](CONTRIBUTING.md)** - how to send a change, what runs on your pull request,
  and what green means when you cannot have the reporting key.
- **[AGENTS.md](AGENTS.md)** - the house rules for anyone working in this repository.
