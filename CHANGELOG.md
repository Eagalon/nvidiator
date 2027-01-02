# Changelog

What changed in each published build, newest first, with the two builds that were withdrawn or never
published kept where they came in the timeline. The form is
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions are semver with build
metadata, as `docs/update-channels.md` describes.

The README's "Latest changes" section is generated from the top of this file by
`tools/changelog.py --write` and is never edited by hand. `tools/changelog.py --check` runs in CI on
every push and in the publish job with the tag it is about to create, so a version with no entry
here, or a README section that has drifted from this file, fails the build and refuses the release.
Write the entry in the commit that sets the version, before the tag.




## [0.2.2-dev.1+build.7] - 2027-01-02, 0.2.2 dev.1 build 7

### Fixed

- **The update check has an index to read, so it stops being refused.** The app asks the update host
  for a small index before it asks GitHub anything, and nothing ever wrote that index, so every check
  ended at GitHub's public API - sixty requests an hour for the whole address - and answered "GitHub
  refused the update check for now" at busy moments. The publish job now writes the index from the
  releases themselves and attaches it, so a check reads it and never needs GitHub at all.

- **About and the update screen say the channel the build was published on.** They worked it out
  from the version string, so a dev build published as a pre-release announced "Update channel:
  stable" and then explained a rule the build was not following. The release job now records the
  channel and the pre-release flag in the APK it builds, and the screens read that.

- **Copy last phrase says nothing has been said yet, instead of blaming the clipboard.** With an
  empty speech history it said "There is no text on the clipboard", which sends a person to check a
  clipboard that was never involved.

- **The add-on store no longer stops the phone talking while it loads.** One call into Python, for
  the "suggested" list, ran on the screen thread while everything else on that screen ran on a
  worker. A Python call there is a frozen reader until it returns.

### Changed

- **One commit now gives one APK.** Every package line in the Python bundle names an exact version,
  and a new constraints file pins the packages those pull in, so the same commit cannot resolve a
  different release on a different day. Build 6 showed why: two builds of one tree twenty minutes
  apart shipped Pillow 11.0.0 and Pillow 13.1.0, and the second was 8 MB bigger.

### Important

- **This is a dev build.** It is signed with the dev channel's key and carries a higher version
  number, so it replaces build 6 on a phone that already has it.

- **What was not verified on a device.** The emulator's speech-net and reader-guard checks still fail
  on this image for the device-admin reason, so those two were not exercised by this build's run
  either. The update index is written by the publish job, but the app only reaches it once the index
  is copied to the update host beside the manifest; until that copy exists the check falls back to
  GitHub exactly as before.

## [0.2.2-dev.1+build.6] - 2027-01-02, 0.2.2 dev.1 build 6

### Changed

- **The download is 36 MB smaller than build 5's again.** Build 5 began shipping the
  SpeechRecognition package so that add-ons importing it would load, and that package turned out to
  carry 43 MB of things an Android phone can never use: 38 MB of PocketSphinx models, whose decoder
  has no Android build in the Python package index this app builds from, and four flac binaries
  built for desktop Linux, macOS and Windows. The app now ships its own build of the package with
  those cut out, so the module and the engines that do work on a phone stay, and the rest goes. The
  arm64 download was 122 MB in build 5 and is 98 MB now.

### Important

- **This is a dev build.** It is signed with the dev channel's key and carries a higher version
  number, so it replaces build 5 on a phone that already has it.

- **What was not verified on a device.** The emulator's speech-net and reader-guard checks still
  fail on this image for the device-admin reason, so those two were not exercised by this build's
  run either. Nothing in the app uses speech recognition: the package is there for add-ons, and an
  add-on that asks for the offline PocketSphinx engine still cannot have it - it fails on the
  missing decoder, as it did before, rather than loading a model nothing could read.

## [0.2.2-dev.1+build.5] - 2027-01-02, 0.2.2 dev.1 build 5

### Changed

- **The ten Python packages the app bundles are pinned, so a build carries the versions that were
  tested.** Add-ons from the store import these, and a package the app does not ship turns an add-on
  off as a missing dependency. Unpinned, the same commit built a different APK on different days:
  python-bidi published a release the day after the list was first added, and the next build of the
  same commit shipped it. Three of the ten are not the newest release, and the reason is the same
  for all three - Chaquopy's index has no Android build of what a newer one needs. python-bidi is
  0.4.2, the last pure-Python release, because from 0.5.0 it is a compiled Rust extension.
  num2words 0.5.6 and SpeechRecognition 3.11.0 are what an unpinned build quietly backtracked to,
  because every newer release of each wants docopt, standard-aifc or audioop-lts and the index
  carries none of them, so the APK had been shipping a 2023 release of SpeechRecognition that
  nobody chose. pluggy is gone: 3.11.0 does not need it. What each package is for is in
  docs/bundled-python.md, and their licences are in LICENSING.md.

### Fixed

- **Two messages that stayed in English now follow the phone's language.** The add-on removal error
  and the default report subject were built from literals rather than string resources, so a
  translated app still said them in English. The scan that looks for untranslated literals now
  catches the shape they were written in, and eight more of the same kind came out with them.

- **The translator's list keeps paragraph breaks.** Six of the app's strings are several paragraphs
  long, and the TSV flattened each onto one line; they now carry their breaks, so a translator sees
  the paragraphs the screen shows. The count of translatable strings in docs/translation/README.md
  was typed by hand and wrong - 653 where the tree has 679 - and is now generated from the list.

### Important

- **This is a dev build.** It is signed with the dev channel's key and carries a higher version
  number, so it replaces build 4 on a phone that already has it.

- **What was not verified on a device.** The emulator's speech-net and reader-guard checks fail on
  this image because device admin will not let the accessibility service start, so those two were
  not exercised by this build's run. The other eight passed: install, editor, settings, add-on,
  launch, about, update and crash.

The package list is muttakimmemon-hash's work, and the translatable strings are sightless-coders'.

## [0.2.2-dev.1+build.4] - 2026-12-31, 0.2.2 dev.1 build 4

### Added

- **The app tells you when the platform takes the reader away.** Twice in one week the reader went
  silent with the app still running: Android cleared its accessibility service and nothing said so,
  which leaves a person with no speech, nothing to read, and no way to know why. A small watch now
  notices, and says one sentence through an engine of its own, posts a notification whose button
  opens the accessibility settings, and - because the state it reports is the state where speech is
  most likely to be broken - waits two seconds for that sentence and then makes a pattern felt
  instead, long, short, long, twice over, so it can be told apart from a message arriving. A person
  who turned the reader off themselves, standing in the accessibility screen, is not told to go
  there: the watch stays quiet for that case and logs it. The notice can be turned off on the
  Settings screen by anyone who finds it more noise than help.

### Fixed

- **Updates install again.** An update downloaded, was checked and was handed to Android's
  installer, and the installer answered "There was a problem parsing the package" about a file that
  was exactly the published APK. The app was writing the file through one of its storage areas and
  serving it to the installer from another - the app keeps a second area so the reader works before
  the first unlock - so the installer was told the file did not exist. Both sides now ask for the
  same folder, the file no longer lives in the cache where the system may clear it, and the
  installer is given the name and the size it asks for as well as the file itself.
- **An announcement says the day the release was actually published.** The release notes carried a
  date worked out from when they were written rather than from when the build went out.
- **The getting-started page gives this build's download sizes.** The old figures were build 2's.

## [0.2.2-dev.1+build.3] - 2026-12-28, 0.2.2 dev.1 build 3

### Added

- **A screen says where it ends, and a list can wrap.** Moving off the last item used to happen in
  silence. The first swipe past the end now says "End of screen" and stays where it is; the second
  wraps to the first item when wrapping is on. At the top it is the same in reverse, with "Top of
  screen". Arriving at either end says nothing extra, so the line belongs to the swipe that tried to
  leave, and both ends play their tone with it.

- **Two switches for that.** Wrapping can be turned off, and the list position can be shown in the
  status bar. Both sit on the Settings screen.

### Changed

- **The app carries two add-ons instead of twenty-four.** Every one of the other 22 is in the NV
  Access add-on store and can be installed from there, so carrying a copy of each only made the
  download bigger: the arm64 APK is 33.2 MB smaller. A first run turns Navigation Sounds on and
  leaves YouTube Skip off.

- **The add-on store lists with no network.** A small copy of the catalogue is inside the APK, so a
  phone that has never been online still shows what the store has instead of an empty list.

- **An older Nvidiator on the phone is named once.** If the phone still has the original author's
  com.irondonkey.nvidiator, the app says so once, by that package name, rather than leaving two
  readers to fight over the same gestures.

- **The update check runs in the background and leaves a notification.** It used to run only from
  the main screen, so a person who never opened the app never heard about a build. It now runs in
  the accessibility service, and what it leaves behind is a notification naming the version and the
  channel rather than a button nobody sees.

- **A download survives leaving the screen.** The download moved into a foreground service, so
  closing the app no longer kills it, and a download that stops leaves a notification carrying the
  reason and a Try again action.

- **The repository states its own licence.** A GPL preamble now sits above NVDA's unchanged LICENSE,
  so what this port is licensed under no longer has to be inferred from a file that belongs to the
  original project.

### Fixed

- **The reader no longer turns itself off when the phone's speech engine is slow to start.** Fifteen
  seconds after the service connected, one look decided that speech had failed and switched the
  reader off, so a phone that had just booted, or whose engine was still coming up, lost its reader
  until it was turned back on by hand. The app now keeps asking: an engine that has not answered
  gets a minute, an engine that says it cannot start still turns the reader off at fifteen seconds,
  a locked phone is waited for instead of being given up on, and a reader speaking through the
  built-in eSpeak voice in core mode is left alone.

### Important

- **This is a dev build.** It is signed with the dev channel's key and carries a higher version
  number, so it replaces build 2 on a phone that already has it.

- **What was not verified on a device.** The end-of-screen and wrap lines are proved by the Java
  tests and by reading the code, not on a phone: the emulator check written for them failed nine
  runs running on the instrument rather than on the app, and was taken out of the run. A person
  confirming them with a phone is the real test.

## [0.2.2-dev.1+build.2] - 2026-12-27, 0.2.2 dev.1 build 2

### Added

- **The app speaks Arabic.** Every one of its own words is translated, in full, and the phone's
  language setting picks it up like any other. The translation is rwtuo's, taken in as it was sent.

### Changed

- **Say all stops on a page that keeps loading more, and says why.** On a feed that loads another
  screenful every time it scrolls, say all used to read on with no stopping point and nothing to say
  it would ever stop. It now stops after 500 items - the number of lines the speech history keeps,
  so a reading cannot outlive the record of what it said - and when the limit is what ended it, it
  says "Say all stopped at its limit." instead of going quiet (issue #21).

- **The update patches and the channel's manifest are attached to the release by the workflow
  itself.** Publishing a build used to need a second token for the patch host; the workflow now
  attaches them with the token it already has, so there is one less thing to keep and one less way
  for a release to half-succeed.

### Important

- **This is a dev build.** It is signed with the dev channel's key, the same one as build 1, and
  carries a higher version number, so it replaces build 1 on a phone that already has it. That was
  not tried on a device here.

- **What was not verified on a device.** The emulator checks have not completed a run: the job hangs
  in the same step every time, four runs in a row, and was cancelled each time rather than left
  hanging. So the two accessibility checks and the say all cap are proved by their tests and by
  reading the code, not on a phone. Everything the build job checks - the Python tests, the Java
  tests, the version, the changelog and both APKs - passed.
## [0.2.2-dev.1+build.1] - 2026-12-26, 0.2.2 dev.1 build 1

### Added

- **The update check reads the project's own server first.** Each channel has a release index on it
  - the newest build, whether it is flagged pre-release, the APK for each phone, and the patches
  that go with it - so the app no longer has to ask GitHub, which allows one address sixty requests
  an hour and answers "refused" once they are gone. GitHub is the fallback for an app that cannot
  reach the server, and if neither answers the app says it could not check instead of guessing.
- **A crash leaves something behind.** An uncaught exception is written to a file with its stack,
  the last log lines and what the build is, and the next start offers to send it through the report
  screen that already exists. Nothing is sent unless you press Send.
- **Help, About says what the build is**, not only which update path it reads: the channel it
  belongs to, and whether the release you installed was published as a pre-release.

- **A bug report can carry the logs that show the fault, and you decide what leaves.** The report
  screen has three boxes - the speech history, the app log and the last crash - all ticked to begin
  with and each uncheckable. Before anything is sent you can open a preview and trim it: each file
  opens in an editor of its own, you delete whatever you would rather not send, and what you leave
  is what uploads, with a first line saying a person trimmed it and how much. A long log is cut to
  its most recent part and says so; a file you trim to nothing is not attached, and the screen says
  which ones did not arrive instead of failing quietly.

### Fixed

- **Opening Settings can no longer reset your language or your voice.** When the language list came
  back empty because the Python side was slow, the chooser fell back to its first row and saved it,
  so a setting nobody touched was gone. A chooser that cannot find the saved value now shows it and
  changes nothing.
- **An add-on's settings dialog speaks a check box's state once**, the way the main Settings screen
  has since the last build, and a value changed inside the dialog no longer leaves the spoken
  description saying the opposite.
- **The launch update check only records a check that ran.** It used to mark itself done before it
  looked, so a check that failed - which it does when GitHub rate-limits the address - stayed quiet
  for six hours.

### Important

- **This is a dev build, and moving to it from 0.2.1 build 11 is a fresh install.** Each channel has
  its own signing key, so Android will not replace one channel's app with another's: uninstall
  build 11 first, and expect your settings, add-ons and the NVDA folder to start fresh.
## [0.2.1+build.11] - 2026-12-25, 0.2.1 build 11

### Added

- **Help, About** is a screen of its own: the version you are running and the name it shows, the
  update channel this build belongs to, and three buttons for where to find Nvidiator - GitHub
  releases, the Telegram channel, and the source code.

### Changed

- **Check for updates no longer says you are up to date when it could not look.** If the app has
  just started and its Python side is not up yet, it waits, says it is starting, and then looks; if
  it still cannot check it says so and asks you to try again in a moment. A check that could not run
  also no longer counts as one of the six-hourly checks, so it cannot silence the next launch.
- **A build takes updates from its own channel and the quieter ones below it**, and never from a
  louder one: a stable build takes stable builds, a release candidate takes release candidates and
  stable, and so on.

### Important

- **This is the first build signed with Nvidiator's own key rather than Android's debug key, so
  installing it over the build you have means uninstalling that one first.** Android will not
  replace a debug-signed app with a properly signed one. That is once, and only this time: every
  release after this one installs over the last without an uninstall. Moving between channels still
  means a fresh install, because each channel has its own key.
## [0.2.1+build.10] - 2026-12-25, 0.2.1 build 9 patch 2

This is **build 9 patch 2**: the patch on build 9, and the name the app shows is "0.2.1 build 9
patch 2". The build number in the version is 10 rather than 9.2 because the number is what a phone
on build 9 compares against, using the comparison inside its own APK: `0.2.1+build.9.2` reads as
build 9 there, so it would have been offered to build 8 and not to the people on build 9. Pre-release
candidate on the 0.2.1 line, versionCode 85, debug-signed, published as a pre-release like every
build of this app. An install on build 9 or build 8 is offered it through the app.

### Added
- Firefox pages are read: its links, images, landmarks and lists carry names the reader understands
  now, a named section no longer hides the text inside it, and a status message is spoken when it
  changes. This is serrebidev's work (#17).
- With split tap turned on, the reader hands your fingers back to Android when the app in front is a
  game or has gone quiet, and takes them again when it is back in charge. This is serrebidev's work
  (#20), and it is the condition that was keeping split tap off by default.

### Changed
- Speech starts sooner after a swipe: the screen's items are listed while the finger is still
  moving, and the focus requests follow the speech instead of coming before it.
- Swipes, letter keys and say all go past the edge of the screen in a web page: a swipe there scrolls
  the page and carries on, and a letter key that finds nothing on the screen asks the browser to
  search the rest of the page. Say all scrolls on with no cap, so a page that keeps loading more
  keeps it going until it is stopped; issue #21 is where that gets a stopping point.
- Parts of a web page above or below the window are skipped rather than listed, because listing a
  long article took seconds.
- A pull request from a fork can be green. The build asked for the reporting key whether or not the
  run had it, and GitHub does not give a fork's pull request this repository's secrets, so every
  contributor's run was red for something that was not their change. The release path is stricter
  than before: the publish job now refuses an APK built without the key.

### Fixed
- A touch, a swipe and a letter key in Chrome no longer stop at the bottom of the screen.

## [0.2.1+build.9] - 2026-12-25

Pre-release candidate on the 0.2.1 line, versionCode 84, debug-signed, published as a pre-release
like every build of this app. An install on build 8 is offered it through the app; an install on
build 7 or earlier follows the stable path and is not.

### Added
- Split tap: keep one finger resting on an item and tap once or twice with another to press it,
  again and again, without lifting the first finger. Android's own second-finger tap only works when
  both fingers are almost in the same place. **Off by default in this build** - Settings, Touch
  interaction, Split tap - because the finger path is not yet gated on game-quiet or sleep mode, and
  a person who cannot navigate cannot reach the setting to turn it off. Turning it on is what needs
  trying on a phone.
- A notification says which app it came from before it reads it - "Telegram: Sam: are you free
  later" - on the lock screen and in the shade alike, because both arrive the same way. With
  Android set to hide sensitive notification content the announcement becomes the app name alone,
  where before it was silence. This is Patricus's report, NVIDIATOR-24, from a Samsung S23.
- My reports: every report this phone has filed, newest first, each with its status and how many
  replies, and a box to add a reply while the ticket is open. When a ticket is fixed or closed the
  box closes, the tracker's own sentence says so, and anything typed is kept with one button to
  file it as a new report.

### Changed
- The accessibility service now declares `android:canPerformGestures`. The app has injected gestures
  for several builds - the double-tap and swipe commands are built on it - but the declaration that
  allows it was missing, so this is the first build where the system records that Nvidiator may
  perform gestures in any app. It is the strongest thing this app is allowed to do, and it is now
  declared rather than assumed.
- Putting a finger on the screen stops speech straight away instead of waiting for the next item.
  On by default; Settings, Speech turns it off, and the setting now says what it does.
- A reinstall or a restore keeps your reports: the installation id travels in Android's backup and
  registers onto the same tickets.

### Fixed
- A button with no name of its own is now named from its id: Plex's "Can't Reach Server" screen could
  not be left because its Retry and Close buttons hide their text, and a button with no name was
  skipped by swipes and by touch. Reported by serrebidev.
- The TalkBack switch turned off the first service whose name contained "talkback", which on a
  phone with Google's suite is Select to Speak, and touch stayed dead after TalkBack went off. This
  is serrebidev's work (#17), with two review fixes on top.
- Settings rows were announced by their state instead of their title, swipes did not cross the two
  windows of tablet Settings, and web pages skipped text inside focusable parts and lost the labels
  of their fields.

### Removed
- The Display over other apps permission, and the prompt that asked for it. The menu draws itself
  over other apps with the accessibility overlay window type, which needs no permission.

## [0.2.1+build.8] - 2026-12-24

Pre-release candidate on the 0.2.1 line, versionCode 83, debug-signed, published as a pre-release
like every build of this app. An install on build 7 or earlier follows the stable path and is not
offered it, so this one has to be installed by hand; from this build on, an install follows the
newest release of any kind and the next one reaches it through the app.

### Added
- The main screen speaks for itself while the reader is off. One line with Android's own voice says
  what the screen is and what to do first, and stops the moment the reader starts. This is the way
  in for someone who has no screen reader installed, who previously could not get past Android's
  accessibility settings at all. Settings, Speech turns it off.

### Changed
- An install whose version carries no channel marker now follows the newest release of any kind,
  pre-release included. Before, every release being flagged pre-release meant those installs were
  offered nothing at all and could not update.

### Fixed
- The tutorial and the quick reference taught three gestures wrong: swipe up then down opens the
  actions menu (the mode switch is three-finger double tap), three-finger swipe down scrolls
  forward rather than reading to the end, and three-finger swipe up scrolls back rather than
  reporting focus. Spell is now listed as having no key instead of naming one that binds nothing.
- The app called NVDA's sounds and wording its own in the accessibility confirmation dialog, the
  accessibility summary and the main screen's introduction. Those three say NVDA's again.
- The changelog appeared on a first install, where it is history from before this app existed,
  stacked above two permission dialogs. It now appears only when the app is updated.
- About named a different repository as the source. It names this one.

## [0.2.1+build.7] - 2026-12-24

Pre-release candidate on the 0.2.1 line, versionCode 82, debug-signed. Only installs that follow
pre-releases are offered it. Both fixes come from a tester's report, NVIDIATOR-16.

### Fixed
- An add-on no longer stops working because one of its commands failed. A command that raises is
  reported ("That command failed: ...") and the add-on keeps running, as in NVDA; before, one
  exception turned the whole add-on off and Reload plugins could not bring it back, because the
  off-switch was saved.
- An add-on command that only has a keyboard shortcut can be given a touch gesture again, from
  Input gestures: tap the command, pick the gesture. The rework in build 2 had left the add-on
  section of that screen as plain text, so the capability looked gone.

## [0.2.1+build.6] - 2026-12-24

Pre-release candidate on the 0.2.1 line, versionCode 81, debug-signed. Only installs that follow
pre-releases are offered it, so a phone on build 5 or on any stable build stays where it is.

### Added
- Report a bug and Send feedback, in Help, on the main screen and next to About. A report is filed
  with the project's tracker and the ticket reference is shown back, so it can be quoted when
  following it up. A bug report carries the app version, build number, Android version, phone model
  and the screen it was opened from; feedback carries the person's own words and nothing else.
- Check for updates, in Help, in About and on the main screen, and once on launch at most every six
  hours. Which channel an install follows comes from its own version, a skipped version stays
  skipped, and the download is handed to Android's own installer.

### Fixed
- The braille keyboard types the dot the key shows. The keys were laid out across the rows while
  everything else read them down the columns, so the key labelled 4 typed dot 2 and dots 3 and 6
  could not be typed at all.
- Core mode ends when the core finally answers, instead of a slow first start leaving the reader on
  the bundled voice for the rest of the session.

## [0.3.0] - 2026-12-24, withdrawn

Published that morning and deleted with its tag the same day: it moved the version line before the
build was ready for one. Nothing was ever offered it, no release or tag for it exists now, and the
next build carried the same contents on the 0.2.1 line instead. What it contained is in the build 5
entry below, which it was published from.

## [0.2.1+build.5] - 2026-12-24, never published

Written, built and documented, then overtaken: the next release moved the version line to 0.3.0, and
when that was withdrawn the build that followed was 0.2.1 build 6. No release or tag ever carried
this version and no install was offered it. Its notes are in
`docs/release-notes/v0.2.1+build.5.md`.

### Added
- Report a bug and Send feedback, in Help and on the main screen, with the ticket reference shown
  back after filing.
- Check for updates, in Help, in About and on the main screen, and once on launch at most every six
  hours.

## [0.2.1+build.4] - 2026-12-24

VersionCode 78. Everything in build 3, plus six more that arrived the same day.

### Added
- Six more commands can be put on a gesture: the commands the service runs are listed in Input
  gestures, so object navigation, focus mode and gaming mode are no longer keyboard-only.

### Changed
- Four more labels and the slider's speech are translatable: the add-on store's bundled and help
  labels, and "Set to", "Already at the top" and "Already at the bottom".

### Fixed
- A slider keeps its value for add-ons, including a state description like "40 percent".
- Braille punctuation and a doubled "cap" are announced correctly.
- A table cell says where it is: "row 2 column 3". Lists are unchanged.
- Single-letter navigation says "No next form field" instead of "No next unknown".

## [0.2.1+build.3] - 2026-12-24

VersionCode 77. Everything here is about the reader staying useful when something goes wrong.

### Changed
- Add-on scripts behave better under load: a gesture no longer queues behind a script that is
  already running, and a script that was slow last time gets a shorter wait.
- Add-on updates are opt-in and off by default, instead of installing themselves at start before the
  reader had said anything.
- The app's own speech and dialog text is translatable: the Actions dialog, the slider speech, the
  add-on store messages, the speech dictionary and the recovery screen read from the app's strings.
  Nothing is translated yet; this is the step that makes translation possible.

### Fixed
- Turning the reader off no longer hangs when the Python core is wedged, which is often why someone
  is turning it off.
- The reader talks at the boot screen, through the bundled voice, instead of staying silent until
  the first unlock.
- Sleep mode is remembered across a restart.
- An add-on in the NVDA folder is never ignored in silence: a package is marked as seen only once
  the install confirmation actually opened.
- Your chosen voice is kept: a failing engine falls back to the phone's voice for the session, says
  one sentence about it, and your choice is tried again at the next start.
- The Recovery screen speaks with its own engine, lists the add-ons it can remove, and its reboot
  button says plainly that it cannot reboot.
- Say All and Read window start speaking at once instead of describing every stop before the first
  word.
- Speech history is written on its own thread and trimmed to the newest 500 lines at start.
- A restart drops phrases from before the engine came back, instead of dumping the whole pile.
- Chat ticks are reported honestly: "consent" is no longer announced as "sent", and "already read"
  is no longer a read tick.

## [0.2.1+build.2] - 2026-12-22

VersionCode 76, and the first build under the side-by-side package name
`com.irondonkey.nvidiator.sidebyside`, so it installs beside the original Nvidiator and beside the
0.2.1 pre-release that used the old package name.

### Added
- A braille keyboard: six dots in two columns with space, delete and enter beside them, usable in
  any app, saying each letter as it is written.
- Contracted braille input, as an option: a word's cells go through liblouis, the translation
  library NVDA uses, so a few cells can stand for a whole word.
- Add-on Store filters: channel, a category, a sort order, and an "include incompatible add-ons"
  switch. Add-ons built for another NVDA version are marked and explained instead of hidden.

### Changed
- "Scan for problems" checks fourteen things rather than seven, runs each check separately so one
  failure does not hide the others, and opens a report screen saying what was fixed and what still
  needs you, with a button to the phone screen that fixes it.
- Four-finger swipe up restarts the reader on Android 11 and newer, where it never worked before.
- The add-on API version matches the app (2025.3), so an add-on is not told it is supported and then
  refused by the store.

### Fixed
- Add-on settings save when you press OK, instead of being lost if Android closed the app.
- The build fails if the bundled braille library or its tables are missing, as it already did for
  the voice, and several test files that printed their failures and then exited successfully now
  fail properly.

## [0.2.1] - 2026-12-21

VersionCode 75, the first published pre-release of this port, on the original package name
`com.irondonkey.nvidiator`.

### Changed
- Roles and states are spoken with NVDA's 156 translated role labels and 51 state labels, instead of
  the enum member's name, so a checkbox is announced as "checkbox" in the phone's language.
- Nothing under `/sdcard/NVDA/addons` installs itself: the folder scan opens the same confirmation
  the "open with" route uses.
- Add-on scripts no longer run on the UI thread, so a script that loops cannot freeze the reader.
- eSpeak NG is built in CI from source rather than committed, and the libraries and voice data are
  checked before the APK is made.

### Fixed
- A phone speech engine that dies after it has started is restarted, and if it does not come back
  the reader says so out loud using eSpeak instead of going silent.

## Earlier builds, from the original author

These came before the fork and are kept as they were written. This repository records no date for
them.

### 7.4

- Removed the spoken All files access prompt at startup. Nothing is spoken and no settings screen
  opens when the screen reader starts. All files access is now an optional button in Settings,
  Add-ons, needed only for the NVDA folder in the file manager.
- At startup, Nvidiator says "Welcome to Nvidiator", using NVDA's welcome wording.
- The interface says Nvidiator instead of NVDA: the Nvidiator menu, Exit Nvidiator, Nvidiator
  Settings, the welcome and exit dialogs, spoken messages and the translations. Internal modules,
  gestures (kb:NVDA+...) and the add-on compatibility layer are unchanged, so NVDA add-ons keep
  working.
- Fixed Weather Plus failing to load: the Windows message-sound constants it uses (such as
  MB_ICONEXCLAMATION) are now provided by winsound, and a sound that cannot play no longer stops an
  add-on.
- Help now has NVDA's What's new and Welcome dialog items.
- The in-app changelog is up to date again, and the permissions note and NVDA folder messages are in
  English.

### 7.3

- NVDA menu now matches NVDA on Windows. Preferences: Settings..., Speech dictionaries, Input
  gestures..., then add-on entries. Tools: View log, Speech viewer, Add-on store..., Python console,
  Reload plugins, then every entry add-ons put under Tools, with sub-menus kept as sub-menus. Help:
  NVDA's entries, then add-on entries.
- Add-on settings panels show only as categories in NVDA's Settings; the separate add-on lists
  (Tools add-ons, Add-on commands, Health scan) are gone from the NVDA menu.
- New Tools > View log (NVDA's log viewer). Reload plugins says "Plugins reloaded".
- Removed the Wine-based DLL synthesizer bridge (wineSynth, Wine DLL proxy) and the Windows Games
  Runner add-on, its file picker mode, Winlator setup screen and install-packages permission.
  Leftover files from them are deleted on first start.

### 5.0

- **Custom Actions Double-Tap Fixed**: NVDA now handles double-tap directly on Android 11+, so
  swiping up or down to pick an action (such as Uninstall, Reply, or Add to Home screen) and
  double-tapping executes that action instead of opening the app or item.
- **Classic Windows NVDA eSpeak & 44+ Voices**: Built-in eSpeak now defaults to the classic Windows
  NVDA Max (`en+max`) voice with real inflection, clean audio startup/teardown, and 44+ selectable
  voices and variants in Speech settings.
- **Smoother, Faster Scrolling Without Jumping to Window Title**: Scrolling stays inside the active
  list or page instead of snapping focus back to the window title, with faster swipe response.
- **Improved Direct Boot Mode**: Hardened pre-unlock startup and eSpeak initialization so Direct
  Boot speaks reliably before first unlock.
- **Resource Monitor, NVDA Battery Report & Day of the Week Fixed**: Resource Monitor reports
  Windows 11 23H2 (`22631.4529`) with no missing revision error, NVDA Battery Report's Generate
  button creates and parses a real HTML battery report from Android battery data, and Day of the
  Week passes the picked date cleanly so it always speaks the right weekday.
