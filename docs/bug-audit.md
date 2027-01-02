# The bug audit: what a person hits, and what it costs to fix

Read-only review of the app at commit `4dafe08` on `dev`, 28 December 2026. Nothing in the app was changed: the only change this review makes to the tree is this file.

It was done by reading the code a person actually runs (the Java in `src/main/java`, the app's own Python in `src/main/python/nvidiator`), the existing tests, and the repository's own history. No device was driven. When the audit ran, the emulator job was hanging on every run and both jobs were cancelled at their limits on 26 December, so everything below is a source-level finding unless it says otherwise. Three of the fixed entries now have emulator checks that read the fact itself rather than the source (`b340fc5`), and those are named where they apply.

The entries are newest first: each carries the date its evidence rests on. Every entry says what it is, how it is known, whether it is proved or suspected, what a fix takes, and who pays for it: a person using the app, or only someone reading the code.

---

## Open

### 1. The reader turns itself off about sixteen seconds after it connects, when the phone's speech engine is slow, missing or not the voice being used (28 December, suspected)

**What it is.** `onServiceConnected` arms a safety net: fifteen seconds after the service binds, if `speech.ready()` is still false and the phone is unlocked, it plays the error sound and calls `disableSelfSafely()` a second and a half later. `disableSelf()` is the app switching its own accessibility service off. From the person's side the reader comes on, says nothing or says a little, and then is gone from the accessibility settings with no explanation beyond a tone.

**How it is known.** `NvidiatorService.java` 327-334. The guard is `speech != null && !speech.ready() && !lockedNow()`. `Speech.ready()` is set in exactly one place, `Speech.java` line 68, when Android's text-to-speech engine reports it has initialised (`ready` declared at 29, read at 47, cleared at 121, 400 and 482). So the net asks one question: did the phone's engine come up. It does not ask whether the reader has said anything.

That matters in three cases. A phone whose TTS engine is slow to start (cold after boot, mid-update, or a cloud voice with no network) never answers inside fifteen seconds. A phone with no usable engine at all never answers at all, so the reader switches itself off sixteen seconds after every connect, for good. And a reader speaking through the bundled eSpeak voice in core mode is audible while `speech.ready()` stays false, because core-mode speech goes through `coreSpeech` and `espeakSpeak` (`NvidiatorService.java` 492-506) and never touches the phone engine.

**Proved or suspected.** Suspected. The mechanism is read from the source and the timing is exact, but nobody has yet shown a phone doing it. The two markers that would show it are already in the log: `No speech after 15 s, turning off so the phone stays usable` (line 331) and `SPEECH-READY: engine started, speech is possible` (line 381). A logcat where the first appears and the accessibility service is off a second later is the proof. Note that the code itself already knows the shape of the problem: the comment above the marker at 375-378 says the app turns itself off fifteen seconds after connecting if no engine became ready, and that this happens on an emulator with a cold engine.

**What a fix takes.** Ask the net whether the reader has spoken by any voice, not whether one particular engine is up: skip it when core mode is speaking, when an add-on voice is chosen, and when the phone has no engine to wait for; and say in words why it is turning off rather than only playing a tone. The rule belongs in a small class with a JVM test, the way `LaunchGate` and `SayAllLimit` are done, so the case can be checked without a phone.

**Who pays.** A person. This is the reader disappearing.

Only entry 1 is still open.

### 10. A downloaded APK is never checked against the digest the index carries (2 January, open, small)

**What it is.** The release index carries a `sha256` for every APK it offers, and nothing in the app
reads it. `updateClient.download` checks that the address is https and that the file is under the
size cap, and the handoff to Android's installer takes the file as it arrived. So a wrong or
substituted APK would be installed if it came over https from the address the index named, and the
digest that could have caught it is decoration.

**How it is known.** `updateClient.py`: `sha256` appears in the documented index shape and in
`pickFromIndex`'s entry, and in the download path it does not appear at all. Read on dev at `abf4ab3`.

**What a fix takes.** Hash the file as it downloads and compare it with the entry's digest before
the installer handoff, and refuse with the reason if they differ. Small and provable, and it needs a
test with a wrong digest. Not in build 7 because build 7 was about the packaging and the four
defects above; it is queued for the next build.

---

## Fixed, and what fixed it

### 2. The update check read a release index that nothing wrote (28 December; fixed in build 7, `tools/publish_patches.py`)

**What it is.** `8b2c67c` made the check read the app's own host first (`<host>/index.json`, `updateClient.py` 293, `checkFromHost` at 410) and fall back to GitHub only when the host cannot answer. The index is the file that can say "there is a newer build for you" with no GitHub at all, can describe a build on a channel this install is not on, and can say whether a build was published as a pre-release. Nothing in the tree writes it: the only two references to `index.json` are the client that reads it and the constant that names it. So today every check that gets past the core still ends at GitHub's unauthenticated API, which is the 60-requests-an-hour-per-address limit that produced the "GitHub refused the update check for now" the owner saw on build 11.

**How it is known.** `git grep index.json` on `dev` returns the reader and the constant, no writer. `8b2c67c`'s own message says the publish job writing the index is "not yet done, and next".

**Proved or suspected.** Proved by absence. What is not proved is the consequence on a phone: with the fallback in place the check still works when GitHub has room, so the visible symptom is the old refusal at busy moments, not a dead check.

**What a fix takes.** Have the publish job write `index.json` when it publishes: one entry per build, with its channel, whether it was published as a pre-release, the version and the asset. Then the GitHub path becomes what it should be, the fallback for a phone that cannot reach the host.

**Who pays.** A person, indirectly: it is the difference between an update check that can be refused and one that cannot.

### 3. About and the update screen called a build "stable" from its version alone (28 December; fixed in build 7)

**What it is.** `Updater.channel()` (`Updater.java` 109-120) reads `BuildConfig.VERSION_NAME` and returns `stable` when there is no dash in it. `AboutActivity` line 49 and `UpdateActivity` line 46 print that. A build whose version carries no marker but which was published as a pre-release therefore describes itself as stable, and the note under it explains a rule the build is not following. This is the half of the owner's third report that is not about GitHub refusing: "it says stable channel, but it is not".

**How it is known.** The function above, and the two call sites. The index the check now reads carries the per-build pre-release fact (`8b2c67c`), and `8b2c67c`'s message says About saying it is the next step, so the fix exists on the wire and is not wired into the screen.

**Proved or suspected.** Proved as a mechanism: the string on the screen comes from the version marker and nothing else. Whether the particular build the owner has installed was published as a pre-release is a fact about the release, not about the code, and it is on the releases page.

**What a fix takes.** Show the running build's own entry from the index (channel and pre-release state) rather than inferring one from the absence of a marker, or carry the channel into the build with a `buildConfigField` the release job sets. Until either is done, the honest wording is weaker: say the channel is inferred from the version, and say what the version is.

**Who pays.** A person, because it is a claim about the build they are holding.

### 4. Copy last phrase said the clipboard was empty when it was the speech history (28 December; fixed in build 7)

**What it is.** `copyLastPhrase` (`NvidiatorService.java` 2374-2383) walks the speech history; when nothing has been said it speaks "There is no text on the clipboard". The clipboard is not involved, and the sentence is often untrue: there may be plenty on the clipboard. The app already has the right words for this case (`history_empty`, "Nothing has been said yet"), used by the speech-history command at 2359.

**How it is known.** The code and the two strings.

**Proved or suspected.** Proved by reading; it is a wrong sentence, not a race.

**What a fix takes.** One string reference: use `history_empty` in that branch.

**Who pays.** A person, mildly. It is the app telling someone something untrue about their own phone.

### 5. The add-on store called into Python on the screen thread (28 December; fixed in build 7)

**What it is.** `OnlineAddonsActivity` 386 calls `store().callAttr("suggested")` inside the block that runs on the UI thread, while the rest of that screen takes care to do its Python work on a worker. The call walks the whole catalogue and asks `addonSupport.status` about each suggested entry.

**How it is known.** The call site and its position inside `runOnUiThread`; the rule it breaks is stated in `SettingsActivity`'s own comment ("Python answers are fetched on a worker thread, never on the screen thread").

**Proved or suspected.** The rule is proved broken. Whether anyone feels it is not: today's suggested list is short, so the work is small. It is a freeze waiting for the list to grow, and a screen reader that freezes is a phone that has stopped talking.

**What a fix takes.** Move the call to the thread the rest of the screen already uses and hand the result back to the UI, the way the search does.

**Who pays.** Only a code reader today; a person later.

---

### 6. Say all never stopped on a page that keeps loading more (25 December; fixed `a986c99`, `78fa3c8`)

Reading a feed went on until the person stopped it and nothing said it ever would. `SayAllLimit` now caps one reading at 500 items, the same number the speech history keeps, and `sayAllNextPart` says "Say all stopped at its limit" when it stops there rather than falling silent. Rule on the JVM, words in `strings.xml`, and the part that is described is kept final for the thread describing it. This is the issue the owner filed as #21.

### 7. Opening Settings could reset the language, and the voice (25 December; fixed `4d58b08`)

When the Python core was slow or failed, the language list came back empty, the saved language was not in it, the spinner fell back to row 0, and Android's own selection callback made the handler save "" as the language. The synthesizer spinner did the same when the chosen add-on voice was missing from an empty list. `SpinnerChoice` now holds both rules: a saved value the list does not have is shown rather than replaced, and a selection event only counts as a choice when it differs from what is saved. Checked on the JVM, and on the emulator by `b340fc5`, which sets the language to `fr_FR`, opens Settings with the core kept from starting, and reads the preference back.

### 8. The launch update check recorded itself before it ran (25 December; fixed `379e5c8`, `f5992d9`)

`MainActivity.maybeCheckForUpdates` stamped the check as done and then ran it, so a check that could not run - the usual case when GitHub rate-limits the address - silenced the next six hours and the person heard nothing. `LaunchGate` now separates the two facts: a check that really ran keeps the next one quiet for six hours, and a check that could not run is retried in twenty minutes. The attempt is recorded either way, and the launch check logs what state it ended in. `b340fc5` checks it on the emulator: with no core, the log must say the check ended in notReady and the stamp must be untouched.

### 9. The add-on settings dialog said a check box's state twice (25 December; fixed `379e5c8`)

Every check box, toggle and multi-select row in an add-on's settings said its state in its own description as well as leaving it on the widget: "say element roles, checked, check box, checked". This was the same defect #22 fixed on the Settings screen; it survived there because the test that guards the rule read `SettingsActivity.java` only. `announceState` now writes the label alone, which also stops the description going stale when an add-on changes a value. `b340fc5` opens the real Navigation Sound Effects panel on the emulator, dumps the accessibility tree and fails if any checkable node carries ", checked" or ", selected" in its description; it then presses OK the way a person does, because that press is what crashed the app.

---

## What this review checked and found clean

- Every `getString(R.string...)` call against `strings.xml`'s format specifiers, machine-checked across all files: no wrong argument counts, no missing strings.
- The speech dictionary's remove path: the screen passes the row index and `bridge.userDictionary` converts it to an int for `removeUserEntry`, so index and pattern agree. It looks like a bug and is not one.
- The gesture and command tables: every gesture in `GESTURES` resolves, every command in `COMMANDS` is reachable and grouped, the API-level gating matches what Android actually sends, and the menu keeps a way in across both touch and keys.
- Menu rows: no dead actions. Rows Python sends without an action go through `runToolsMenuItem`, and every built-in action has a case in `NvdaMenu.runAction`.
- The update install path: the signature is compared against the running app before the installer is opened, another channel's APK is deleted rather than offered, the download is capped at 200 MB, and a rebuilt patch is rejected and deleted when its signature differs.
- The add-on store's install path: confirm before install, decline deletes the download, failures are said in words.
- The Python console's history starts at the newest command; the older "first Previous gives the oldest command ever typed" is gone.

## What this review could not settle

- Anything that is only true on a phone. No device was driven, and at the time of the audit the emulator job could not finish, so the entries above rest on the source, the tests and the history. Where a finding now has an emulator check, that is said; where it does not, it needs one.
- Whether the Arabic translation reads well. The mechanical side was checked when the pull request was open: same string names as the English, no duplicates, no empties, every format specifier matching. The wording needs a speaker.
- The suspected dropout in entry 1. It is the one entry here that would explain a reader vanishing shortly after it comes on, and it needs a logcat with the accessibility service being switched off, not another reading of the source.
