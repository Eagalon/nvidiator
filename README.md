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

### 0.2.2 dev.1 build 2 - 27 December 2026
- **The app speaks Arabic.** Every one of its own words is translated, in full, and the phone's language setting picks it up like any other.
- **Say all stops on a page that keeps loading more, and says why.** On a feed that loads another screenful every time it scrolls, say all used to read on with no stopping point and nothing to say it would ever stop.
- **The update patches and the channel's manifest are attached to the release by the workflow itself.** Publishing a build used to need a second token for the patch host; the workflow now attaches them with the token it already has, so there is one less thing to keep and one less way for a release to half-succeed.
- 2 more changes are in CHANGELOG.md.

### 0.2.2 dev.1 build 1 - 26 December 2026
- **The update check reads the project's own server first.** Each channel has a release index on it - the newest build, whether it is flagged pre-release, the APK for each phone, and the patches that go with it - so the app no longer has to ask GitHub, which allows one address sixty requests an hour and answers "refused" once they are gone.
- **A crash leaves something behind.** An uncaught exception is written to a file with its stack, the last log lines and what the build is, and the next start offers to send it through the report screen that already exists.
- **Help, About says what the build is**, not only which update path it reads: the channel it belongs to, and whether the release you installed was published as a pre-release.
- 5 more changes are in CHANGELOG.md.

### 0.2.1 build 11 - 25 December 2026
- **Help, About** is a screen of its own: the version you are running and the name it shows, the update channel this build belongs to, and three buttons for where to find Nvidiator - GitHub releases, the Telegram channel, and the source code.
- **Check for updates no longer says you are up to date when it could not look.** If the app has just started and its Python side is not up yet, it waits, says it is starting, and then looks; if it still cannot check it says so and asks you to try again in a moment.
- **A build takes updates from its own channel and the quieter ones below it**, and never from a louder one: a stable build takes stable builds, a release candidate takes release candidates and stable, and so on.
- 1 more change is in CHANGELOG.md.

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
