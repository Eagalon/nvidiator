# Nvidiator 7.5, from the original author, compared with this port

The original author published his 7.5 source as a zip: `references/Nvidiator-7.5-source.zip`,
37,685,687 bytes, one top-level directory `nvda_v3` with 702 files. This document is what it
contains, what it fixes, what it does not fix, and what merging it into this port would cost.

Everything here was established by diffing the 7.5 tree against the 7.4 base this port started
from (`afab927`), not by reading the changelog. Where a claim rests on the 7.5 README instead, it
says so.

## What it contains

The tree has the same 699 files as the 7.4 base plus exactly three, and nothing was deleted:

- `src/main/java/com/irondonkey/nvidiator/NvdaMenu.java` (new, 222 lines)
- `src/main/java/com/irondonkey/nvidiator/HealthReportActivity.java` (new, 80 lines)
- `tests/test_v75_settings_roundtrip.py` (new)

Changed files, with what each now does:

**NvdaMenu.java.** The whole menu, lifted out of `NvdaMenuActivity` into a class that draws itself
into a `Host` interface: `ctx`, `page(title)`, `sub(section, title, rows)`, `back()`, `closeAll()`,
`openAndClose(Intent)`, `gone()`, `ui(Runnable)`. It holds every page the menu had: the top page
(menu title, the Recovery entry in core mode, Preferences, Tools, Help, Reset config, Save config,
Exit), preferences, tools, submenu, help and exit. `fillMenu` runs `NvdaPy.menuTree` on a
background thread and fills NVDA's own entries, with fallbacks when Python is not up yet. It is
reached two ways only: from `NvdaMenuActivity`, inside this app's own screens, and from
`NvidiatorService`, over any other app. One menu definition, two renderers.

**NvdaMenuActivity.java.** Now a `Host` and nothing else: the menu body is gone from it. It adds
`showing()`, which is the live reference plus `!isFinishing() && !isDestroyed()`, and
`closeAllPages()`. `sub()` carries the submenu's title and rows as intent extras.

**NvidiatorService.java.** Four hunks, none of them near this port's four fixes:

- `back` and `home` consult the overlay: back goes up a page when the overlay menu is open, home
  dismisses it first.
- `openMenu` is rewritten. Inside this app's own screens it opens the menu as a screen; over any
  other app it draws the menu itself, with no activity start at all. The old 700 ms fallback and
  its `menu_overlay_fallback` announcement are gone.
- The overlay is no longer a hand-built list. It is a full-screen opaque titled window hosting
  `NvdaMenu` through `overlayHost`, with a page stack, `overlayMenuBack()` popping it or closing at
  the top, a `ScrollView` that swallows BACK and ESCAPE, focus moved into the overlay 250 ms after
  each page, and a generation counter so a stale focus pass cannot land on a newer page.
- The health scan merges the Python problems with phone-side checks (speech readiness and restart,
  storage under 200 MB with a cache clear, battery optimisation, notifications) and opens
  `HealthReportActivity` when anything was found.

**HealthReportActivity.java.** Renders that report: what was fixed first, then what still needs the
user, each with a button to the screen that fixes it when the problem carries an action.

**healthScanner.py.** Five new checks: `_checkMainConfig` (a config file that will not parse is
backed up to `.broken` and written again), `_checkSettingsSave` (a write test, then a save of
anything pending), `_checkMissingModules`, `_checkLeftovers`, `_checkLogSize`. Its header now says
it runs from the "Scan for problems" command rather than from the NVDA menu.

**storeClient.py.** Adds `submissionTime`, `minNVDAVersion` and `lastTestedVersion` to each entry,
`isCompatible()` implementing NVDA's rule against `addonAPIVersion.CURRENT` and `BACK_COMPAT_TO`,
and `CATEGORIES`/`categoriesOf()`, keyword categories because NV Access's catalogue has no category
field.

**OnlineAddonsActivity.java.** Channel, category and sort filters plus an include-incompatible
toggle (`chooseChannel`, `chooseSort`, `chooseCategory`, `updateFilterLabels`).

**gui/settingsDialogs.py.** Add-on panels now run `isValid`, `onSave` and `postSave` in NVDA's
order, write the config to disk immediately (`_saveConfigNow`), and destroy the panel on close so a
reopen rebuilds from what was saved. Add-on dialogs also save on OK. The new test covers it.

**addonAPIVersion.py.** `CURRENT` 2025.1.0 becomes 2025.3.0, matching `buildVersion`, which already
said 2025.3 in 7.4. This port was internally inconsistent: an add-on declaring 2025.2 was judged
against 2025.1 while the core reported 2025.3.

**Wording.** "NVDA for Android" becomes "Nvidiator" in `addonHandler.py`,
`batteryReportAndroid.py`, `buildVersion.version_detailed` and `healthScanner`'s comments.

**build.gradle.** `versionCode` 75, `versionName` "7.5". Nothing else. **AndroidManifest.xml.** One
line, `HealthReportActivity`. **strings.xml.** Exactly one string changed, `changelog_text`: no
string added, none removed, 391 in both. **README.md.** The 7.5 changelog section. **.gitignore.**
Only `.commandcode/` removed.

## The locale files are not a locale update

107 of the 128 `.dic` files differ, which reads as a locale refresh from a newer NVDA. It is not.
Every one of the 107 differs only by CRLF line endings; normalising the line endings makes all 128
identical. The data is unchanged. This matters for review: without that check, the 7.5 change
looks like a 107-file locale rewrite and a merge looks far bigger than it is.

## What 7.5 does not fix

None of the four things this port fixed, and the evidence is file identity rather than judgement:

| This port's fix | In 7.5 |
| --- | --- |
| Roles and states spoken with NVDA's translated labels | `utils/displayString.py` is byte-identical to 7.4; it still returns the member's own name |
| A speech engine that dies is restarted, and the failure is spoken | `Speech.java` is byte-identical to 7.4, and there is no `SpeechWatch` |
| Nothing in `/sdcard/NVDA/addons` installs itself | `Addons.java` is byte-identical; the folder scan still installs |
| Add-on scripts off the UI thread | `Addons.java` is byte-identical; there is no `ScriptGate` |

There is no overlap to adjudicate: 7.5's changes are in the menu, the health scan, the store,
settings panels and version strings. His nearest neighbour to this port's work is the add-on
settings persistence fix, which is the same family (Android can kill the app whenever it likes) but
a different bug.

## What 7.5 had that this port lacked, and where each now stands

Every item below is landed on `dev`; the commit is named so the claim can be checked.

1. **The menu.** One menu, and it opens over other apps. Landed (`6dc309f`); see the next section.
2. **Add-on settings panels did not persist.** Landed (`6af6beb`). The panel now runs `isValid`,
   `onSave`, `postSave` in NVDA's order, the configuration is written to disk immediately, and the
   panel is rebuilt from what was saved instead of what was on screen. This was silent data loss,
   not a missing feature.
3. **The health scan.** Landed (`2e052b0`). Five new checks (NVDA's own settings file, whether
   settings can be saved at all, add-ons blocked on a missing module, leftover downloads and
   temporary packages, a log past 5 MB), each run inside its own guard so one that trips no longer
   ends the scan; the phone-side checks (speech ready, an engine installed, storage, battery
   optimisation, notifications) merged into the same report; and `HealthReportActivity` listing
   what was fixed and what still needs the user, each with a button to the phone screen that fixes
   it.
4. **Add-on Store filters and compatibility rules.** Landed (`92b16fe`). Channel, category and sort
   filters, the include-incompatible switch, and NVDA's rule at both ends (`isCompatible`). Against
   today's catalogue 558 of 859 add-ons are compatible under this build's `CURRENT` and
   `BACK_COMPAT_TO`; the rest are listed, marked and counted rather than dropped, because most of
   them still run with stand-ins.
5. **`addonAPIVersion` 2025.1 against `buildVersion` 2025.3.** Landed (`c415357`), with a test that
   fails on the old value.
6. **Wording.** Landed (`c415357`): "NVDA for Android" is gone from the error messages and the
   battery report.

## The menu, and why it failed

The original author's complaint was that on some phones the menu does not open, and that a second
menu was added instead of fixing it. Both halves were true of this port.

**Why it did not open.** `openMenu` started `NvdaMenuActivity` from the service. Android 10
restricted background activity starts, and MIUI, ColorOS and Funtouch block them outright unless
the phone's own "display pop-up windows while running in the background" switch is on, which is a
different switch from the overlay permission. `startActivity` does not throw in that case: it
returns and nothing appears, so the reader has no menu and no error.

**Why the fallback made it worse.** The 700 ms fallback tested `NvdaMenuActivity.live`, a
`WeakReference` set in `onCreate` and never cleared. A menu the ROM killed left `live` non-null and
suppressed the fallback; a slow start drew the fallback and then the activity, giving two menus at
once. And the fallback was a different, shorter menu (Settings, Gestures, Store, Health scan,
Speech viewer, Console, Time, Battery, Exit, Close), so the user never saw Preferences, Tools,
Help, Reset config, Save config or any add-on's entries.

**A second cause that is not the ROM's.** Two of the three default menu gestures only exist from
Android 11: `2fingerDoubleTap` and `3fingerTap` are API 30, and the double-tap-and-hold pair is
API 31. `GestureMap` counted all of them at every API level, so on Android 10, where
`swipeDownRight` is the only menu gesture that exists, a user could move it away on the promise
that two other menu gestures remained, and be left with no menu at all.

**What the fix looks like.** One menu definition drawn by the service over other apps, with the
activity used only inside this app's own screens and the corrected `showing()` test; an API-aware
gesture table, so a gesture the phone cannot send is never offered, counted or accepted; and the
menu kept reachable across touch gestures and keys together once keys became rebindable. This port
has all three.

## What a merge would cost

Measured by doing it in a scratch clone, not estimated: a branch from `afab927`, the 7.5 tree
committed on it as one commit, then `git merge dev`.

**Three conflicts:**

- `.gitignore` (`.commandcode/`)
- `build.gradle` (`versionCode`/`versionName` against this port's eSpeak and signing changes)
- `src/main/res/values/strings.xml` (`changelog_text`)

All three are mechanical.

**`NvidiatorService.java`: zero conflicts**, although both sides changed it. This port's changes
are at lines 161, 4218, 4231 and 4489 (the speech failure path and add-on script dispatch); 7.5's
are at 1616 and 3217 to 3376 (commands, `openMenu`, the overlay, the health scan). No hunk is within
a hundred lines of another. A clean textual merge is worth what a textual merge is worth: the two
behaviours compose because they touch different parts of a 3,400-line file, and the merged result
still has to be read.

**`NvdaMenuActivity.java`: zero conflicts**, because this port never touched it. 7.5's rewrite
replaces the old one wholesale.

So the honest answer is that this is an ordinary merge, not a rebase and not a hand re-application.
The work is the three conflicts, a review of the auto-merged service, and normalising the 107 CRLF
locale files so the merge does not read as a locale rewrite.

The zip carries no history, so 7.5 enters as a single commit on a branch; the merge is then a
normal two-parent merge.
