# Getting started with Nvidiator

Nvidiator is an unofficial screen reader for Android. It brings NVDA's sounds, wording, touch
gestures and keyboard commands to a phone, along with NVDA's add-on support and its Python console.
It is not made or endorsed by NV Access.

This page is for someone who has just installed it and has never opened it. It goes screen by
screen: what you land on, what is there, and what to do next. Everything here describes **0.2.2 dev.1 build 7**, the pre-release on the Releases page.

Keep your current screen reader installed. Nvidiator is a pre-release and is not yet meant to be
your only reader.

If you read only two sections, read [The four gestures to learn
first](#the-four-gestures-to-learn-first) and [Getting out](#getting-out). Between them they are
how you use the phone and how you get your old reader back.

## Before you install

- **Android 7 or newer.** The one-finger gestures work on every version. Two-, three- and
  four-finger gestures need **Android 11 or newer**; on an older phone the system never sends them,
  so the app does not offer them.
- **A 64-bit phone.** The APK is built for arm64 phones; a phone that is 32-bit only cannot run it.
- **It is a big app.** NVDA's Python core and the eSpeak voice are inside the APK: the arm64 build
  is about 89 MB, and the universal one about 95 MB. The first start takes a while.
- **It is debug-signed.** If you have an older build signed with a different key, Android will
  refuse to install over it. Uninstalling the old build first works, but its settings go with it.
- **The published APK is the side-by-side build.** Its package name is different from the original
  Nvidiator, so it installs as a second app and leaves an existing Nvidiator alone.

## Install it

1. Open the [Releases page](https://github.com/Eagalon/nvidiator/releases) and open the newest
   pre-release. It has three `.apk` files: download the **arm64-v8a** one for almost any phone, or
   the **universal** one if you are not sure which your phone is.
2. Open the downloaded file, from the notification or from Downloads. Android asks whether to allow
   that app (your browser or file manager) to install unknown apps. Allow it, go back, and tap
   Install.
3. Play Protect may warn that it does not recognise the app. It is debug-signed, so it is not in
   Play. Choose to install anyway.
4. Tap Open.

## First open: the main screen

The app opens on a screen titled **Nvidiator**. Your current screen reader reads it. Nvidiator has
no voice of its own until it is turned on as an accessibility service, with one exception, new in
this build: while the reader is off, the screen says one line with Android's own voice - what the
screen is, and what to do first - and stops the moment the reader starts. Settings, Speech turns
that off. It is there for someone who has no screen reader installed yet and would otherwise be
stuck at Android's accessibility settings.

Before you can read the screen, one dialog is waiting: **Permissions for add-ons.** It explains
that add-ons can use the microphone, Bluetooth audio and notifications, with Allow and Not now.
Allow leads to Android's own permission prompts.

If this is an update rather than a first install, the changelog comes first: **Nvidiator 0.2.1
build 9 - what is new**, with one OK button. It no longer appears on a first install, where it was
history from before this app existed, stacked above a permission prompt.

Under the dialogs is the screen itself, in this order:

- The intro paragraph, saying what Nvidiator is and that it is not made or endorsed by NV Access.
- A status line: "Nvidiator is off. Turn it on in Accessibility settings, under Installed apps or
  Downloaded apps." When the reader is running it says "Nvidiator is on."
- Heading **Before you turn it on**, then four safety points: the volume-key shortcut still works
  while Nvidiator is on; if no speech starts within 15 seconds it plays an error sound and turns
  itself off; how to exit (the Nvidiator menu, or Nvidiator+Q twice on a keyboard); and turn
  TalkBack off while Nvidiator is on, because two readers fight over every touch.
- Button **Open Accessibility settings**.
- Button **Tutorial**.
- Button **Settings...**.
- Button **Python console**.
- Button **Switch from TalkBack to Nvidiator**. Without a one-time permission given from a computer
  it only explains what that permission is.
- Heading **Switching with TalkBack**, then the `adb` command that grants that permission and lets
  Exit switch readers in one step.
- Heading **About...**, then the About button.
- Heading **Help**, then **My reports**, **Report a bug...**, **Send feedback...** and **Check for
  updates**.

What to do next: read the safety points, then **Open Accessibility settings**. If you would rather
learn the gestures first, open **Tutorial** now: it works before the reader is on, and its practice
button is the only part that needs it.

## Turn it on

In Android's Accessibility settings, find **Nvidiator (Android port)** under Installed apps or
Downloaded apps, open it, and turn on **Use Nvidiator**. Android shows its own confirmation dialog.
It says Nvidiator can read everything on the screen and perform actions for you, that the
accessibility shortcut (hold both volume keys) still works while it is on, and that it turns itself
off if no speech starts within 15 seconds. Allow it.

The Nvidiator menu opens over other apps without any extra permission: it uses the accessibility
overlay window type, which an accessibility service may use by itself. If a phone refuses to draw
it over a particular app, the menu opens inside Nvidiator instead.

## What you hear when it starts

- A start sound.
- **"Welcome to Nvidiator."**
- For the first three starts only, the hint: "Nvidiator is on. For the Nvidiator menu, swipe down
  then right, or tap with three fingers. To get back to TalkBack, choose Exit in that menu, or hold
  both volume keys."
- If TalkBack is still running: "TalkBack is also on. Turn one of them off."
- About a second and a half later, the **Welcome** dialog opens. It is titled "Welcome to
  Nvidiator", with the heading "Welcome to Nvidiator!" and NVDA's own welcome text, which talks
  about the Nvidiator key and Nvidiator+N on a keyboard. Under it is the Android line: "On a touch
  screen, swipe down then right, or tap with three fingers, to open the Nvidiator menu. Hold both
  volume keys to use your accessibility shortcut." Then **Options**, with two checkboxes, "Use
  CapsLock as an Nvidiator modifier key" and "Show this dialog when Nvidiator starts", and OK.

What to do next: turn TalkBack off. Then learn four gestures.

The welcome dialog can be opened again at any time from the menu, Help, **Welcome dialog...**.

## The four gestures to learn first

- **Slide one finger** around the screen. Each item under your finger is announced.
- **Double tap** anywhere. It activates the last item you heard.
- **Swipe right** for the next item, **swipe left** for the previous one.
- **Two-finger tap** stops speech (Android 11 and newer).
- **Putting a finger down** stops speech at once, before Android works out what the gesture is.
  That is on by default, and Settings, Speech has **Stop speech when a finger lands, and with a
  double tap** to turn it off, which is worth doing if a resting finger keeps cutting a sentence
  short.

At the end of a screen, the swipe that tries to leave says so: **swipe right** past the last item
and you hear "End of screen", and the reader stays where it is. A second swipe in the same direction
wraps round to the first item if wrapping is on, and says "End of screen" again if it is off. At the
top it is the same in reverse, with "Top of screen". Arriving at the last item says nothing extra,
so the line always means you tried to go past it.

Then the menu: **swipe down then right**, or **three-finger tap**, or **two-finger double tap**.
The first of those is a one-finger gesture and works on every Android version. If you ever lose the
menu, it is the one to remember.

## The Nvidiator menu

It opens as a full screen with a title, and either inside the app or over whatever app you were
using. At the top is a line reminding you of the gestures and the key that open it.

- **Preferences** opens NVDA's Preferences submenu: **Settings...**, **Speech dictionaries** and
  **Input gestures...**, plus anything an add-on adds there.
- **Tools** opens NVDA's Tools submenu: **View log**, **Speech viewer**, **Add-on store...**,
  **Python console** and **Reload plugins**, with anything an add-on adds, then **Scan for
  problems**.
- **Help** opens: **Tutorial**, **Commands Quick Reference**, **What's new**, **Report a bug...**,
  **Send feedback...**, **Check for updates...**, **License**, **Welcome dialog...** and
  **About...**.
- **Reset configuration to factory defaults** clears the app's settings but keeps your chosen speech
  engine.
- **Save configuration** says "Configuration saved"; settings are saved as you change them anyway.
- **Exit** opens a second screen, "What would you like to do?", with **Exit**, **Exit to TalkBack**,
  **Restart** and **Cancel**.

Every item may also have a small grey line under it naming a gesture or key. That line is a tooltip
for sighted users and is deliberately not spoken, so the menu reads as a short list of names.

A **Recovery** entry appears above Preferences only when the reader has fallen back to core mode
(see [When something goes wrong](#when-something-goes-wrong)).

## Settings

Menu, Preferences, **Settings...**, or Nvidiator+Ctrl+G on a keyboard. The screen is titled
**Nvidiator Settings** and opens on a list of categories, each a button:

- **General**: Nvidiator's language, and whether the start and exit sounds play.
- **Speech**: synthesizer, voice, rate, pitch, volume, usage hints, punctuation and symbol level,
  speech mode, rate boost, capital letters, typed characters, and the speech dictionary.
- **Keyboard**: which keys act as the Nvidiator key, typed character and word echo, and speaking
  command keys.
- **Braille keyboard**: see [Braille keyboard](#braille-keyboard).
- **Object Presentation**, **Document formatting**, **Browse Mode**, **Touch Interaction**: what is
  announced while you move around, how touch and lists behave, and which volume Nvidiator speaks on.
- **Advanced**: explore by touch, audio ducking, the volume of Nvidiator's own sounds, and the two
  list switches - **Wrap around at the ends of a list**, and **Show the list position**, which puts
  the item's place in the status bar.
- **Mouse**: following a connected pointer.
- **TalkBack**: the one-time permission that lets Exit switch readers.
- **Add-ons**: automatic add-on updates, the add-on permission screen, and the NVDA folder in your
  file manager.
- **Gaming mode**: apps where Nvidiator goes quiet until an edit box appears.
- Any add-on that has settings adds its own category here.

Choosing a category shows its panel in place of the list, and **Back** returns to the list. Close is
at the bottom. Every change is saved as you make it.

The first setting worth changing is in **Speech**: the synthesizer and voice. Nvidiator uses the
phone's own text-to-speech engine by default, so if your phone has one installed, speech works
without anything else.

## Learning and changing gestures

Three screens, for three different questions.

**Tutorial** (main screen, or menu, Help, **Tutorial**) is nine short steps covering explore, move,
text, read, the menu, the Android buttons, input help, a keyboard, and getting out. It ends with
**Practise**: a button that turns input help on, so each gesture you try says what it does instead
of doing it. Under that are three reference lists, **Touch gestures**, **Keyboard (Nvidiator key:
Insert or Caps Lock)** and **Single letter navigation (Shift goes back)**, and Close.

**Commands Quick Reference** (menu, Help) is the same reference lists without the nine steps.

**Input gestures** (menu, Preferences, **Input gestures...**) is the one that is always right,
because it reads the phone's actual bindings. It has a **Filter by:** box, then the commands under
headings: Navigation, Reading, Speech, Editing, System, Menus and settings, and Add-on gestures.
Each row reads as "command: what runs it", or "unbound" when nothing does. Tap a command to get
**Reset this command**, **Add a touch gesture**, **Add a key**, and **Remove** for each binding it
has. A gesture that already runs something else is not taken over silently: you are told what it
would displace and can refuse. **Reset to factory defaults** clears every change you have made.

**Input help** is how you find out what a gesture does without reading anything: four-finger tap
(Android 11 and newer) or Nvidiator+1 on a keyboard turns it on, every gesture then says what it
does instead of doing it, and the same gesture turns it off again.

## Touch gestures

These are the defaults in build 9 patch 2. Input gestures is where to look if yours differ, because
you or an add-on can change any of them.

One finger, every Android version:

- **Slide one finger**: explore by touch. Each item is announced as you reach it.
- **Double tap**: activate the item you last heard.
- **Split tap**: keep one finger on an item and tap anywhere with another finger, once or twice, to
  activate that item (Android 13 and newer). The first finger can stay down: tap again, or slide to
  another item and tap there. Settings, Touch Interaction has a switch for it. With the switch off,
  Android recognises the touch gestures instead of Nvidiator.
- **Swipe right**: next item. In text mode, next character.
- **Swipe left**: previous item. In text mode, previous character.
- **Swipe up**: the item that contains this one. In text mode, the previous line.
- **Swipe down**: the first item inside this one. In text mode, the next line.
- **Swipe down then up**: read from here to the end of the screen.
- **Swipe up then down**: the actions menu for the focused item, the same idea as TalkBack's actions.
- **Swipe down then right**: the Nvidiator menu.
- **Swipe down then left**: Back.
- **Swipe up then left**: Home.
- **Swipe left then up**: Recent apps.
- **Swipe right then down**: Notifications.
- **Swipe up then right**: the Speech viewer.
- **Swipe left then down**: the title of the current app or window.
- **Swipe right then up**: the time. Do it twice quickly for the date.
- **Swipe left then right**: in an edit box, clear it; anywhere else, report the current item.
- **Swipe right then left**: in an edit box, paste; anywhere else, move to the focused item.

On a slider, **swipe up** and **swipe down** raise and lower the value instead of moving away from
it, and on an item that offers actions they step through the actions. That is deliberate: it keeps
a slider reachable without leaving it.

Two, three and four fingers, Android 11 or newer:

- **Two-finger tap**: stop speech.
- **Two-finger double tap**: the Nvidiator menu.
- **Two-finger triple tap**: punctuation and symbol level.
- **Three-finger tap**: the Nvidiator menu.
- **Three-finger swipe right**: next word. **Three-finger swipe left**: previous word.
- **Three-finger swipe down**: scroll the page forward. **Three-finger swipe up**: scroll back.
- **Three-finger double tap**: switch between object mode and text mode.
- **Three-finger triple tap**: speech mode.
- **Four-finger tap**: input help on and off.
- **Four-finger double tap**: the Python console.
- **Four-finger swipe up**: top of the page. **Four-finger swipe down**: bottom of the page.
- **Four-finger swipe left**: the navigation bar. **Four-finger swipe right**: the status bar.

## Keyboard

With a Bluetooth or USB keyboard, the Nvidiator key is **Insert** or **Caps Lock**; both are on by
default and either can be turned off in Settings, Keyboard.

- **Nvidiator+N**: the Nvidiator menu.
- **Nvidiator+Q twice**: exit Nvidiator. The first press says "Press again to exit Nvidiator."
- **Nvidiator+Down arrow** or **Nvidiator+A**: read from here to the end.
- **Nvidiator+Up arrow** or **Nvidiator+L**: report the current item.
- **Nvidiator+Tab**: report the focused item.
- **Nvidiator+T**: the title of the current app or window.
- **Nvidiator+B**: read every control in the active window.
- **Nvidiator+Enter**: activate.
- **Nvidiator+Space**: switch between browse mode and focus mode.
- **Nvidiator+S**: speech mode. **Nvidiator+P**: punctuation and symbol level.
- **Nvidiator+1**: input help. **Nvidiator+2** and **Nvidiator+3**: speak typed characters and
  typed words.
- **Nvidiator+C**: read the clipboard.
- **Nvidiator+Shift+S**: sleep mode for the current app.
- **Nvidiator+F12**: the time, twice quickly for the date.
- **Nvidiator+F1**: the Speech viewer.
- **Nvidiator+Shift+B**: battery status.
- **Nvidiator+Shift+arrows**: object navigation, next, previous, containing, first inside.
- **Nvidiator+Numpad 4, 6, 8, 2 and 5**: object navigation, and the current item. **Numpad star**
  activates.
- **Nvidiator+Ctrl+arrows**: the synthesizer settings ring, rate, pitch and volume.
- **Nvidiator+Ctrl+G**: Settings. **Nvidiator+Ctrl+Z**: the Python console.
- **Control** on its own: stop speech.

In a web page, while you are not typing in an edit box and not in focus mode, **Down arrow** and
**Up arrow** go to the next and previous item, and **Enter** or **Space** activates the current one.

Single letter navigation works while you are not typing in an edit box and not in focus mode:
**H** heading, **K** link, **B** button, **E** edit field, **F** form field, **X** check box,
**C** combo box, **R** radio button, **L** list, **I** list item, **G** graphic, **D** landmark,
**T** table. Hold **Shift** to go back. In a web page they search the whole page, also the part that is
not on the screen, and swipes and say all scroll the page by themselves.

Firefox pages are read the same way Chrome's are: its links, images, landmarks and lists carry names
the reader understands, and a named section no longer hides the text inside it. Speech starts sooner
after a swipe, because the screen's items are listed while your finger is still moving.

Two things to know in a web page. Swipes and say all scroll the page themselves when they reach the
edge of what is on the screen, so they carry on into the rest of the page, and letter keys ask the
browser to search the whole page rather than the part on the screen. Parts of a page above or below
the window are skipped rather than listed, because listing a long article took seconds. And say all
has no stopping point of its own: on a page that keeps loading more as you scroll, it keeps going
until you stop it.

## Add-ons

Nvidiator runs NVDA add-ons. Parts that need Windows, such as app modules, synthesizers and
braille drivers, do nothing on Android. Global plugins, scripts, events, speech and sounds work.

**Add-on store** (menu, Tools, **Add-on store...**) has three ways in: **Browse online add-ons (NV
Access catalogue)**, **Install from external source** for an `.nvda-addon` file, and **Add-ons
inside the app**, a few that work without internet. Under **Installed add-ons** each add-on shows its
version and state, with **Enable** or **Disable**, **Help**, and **Remove**.

**Online add-ons** is NV Access's catalogue filtered to what can run here: a search box, buttons for
**Channel**, **Category** and **Sort by**, **Include incompatible add-ons**, **Refresh the list**,
**Check for add-on updates**, and the results, each with **Install**. Only install add-ons from
people you trust; the store says so before the first install.

**Add-ons** with commands of their own are given gestures in **Input gestures** (menu,
Preferences), under **Add-on gestures** at the end of the list. That section lists every command an
installed add-on has, what runs it now, and whether that is a gesture the add-on came with, a
keyboard shortcut, or one you gave it. Tap a command to give it a touch gesture or a key; once it
has one, that gesture runs it. Add-ons written for keyboard shortcuts can be given a swipe this
way, which is the point: their shortcuts mean nothing on a phone.

**Add-on permissions** (Settings, Add-ons, **Add-on permissions**) lists the phone permissions an
add-on may want, location, camera, contacts, calendar, microphone and notifications, each with
**granted** or **not granted**. Nothing is asked at install; tapping a permission that is not granted
asks for it, and tapping one that is opens the app's settings where it can be revoked.

## Braille keyboard

Settings, **Braille keyboard** turns on an on-screen braille keyboard: dots 1, 2 and 3 down the left,
4, 5 and 6 down the right, with space, delete and enter in the last column. A chord of fingers is one
cell and a word is written when you press space. It needs no braille display. Android only lets you
choose a keyboard you have switched on, so the section has a button for the phone's keyboard
settings and one for the keyboard picker. **Contracted braille input** translates cells into whole
words instead of typing computer braille.

## Reporting a bug, and sending feedback

Menu, Help, **Report a bug...**, or the same button on the main screen. The screen has **Subject**,
**Details**, **Your name (optional)**, **Send the report** and **Cancel**. A bug report also sends
the app version, build number, Android version, phone model and the screen you opened it from.
Feedback sends only your words.

When it goes through you get "Filed as NVIDIATOR-16. Quote that reference if you follow it up." Keep
that reference: it is what the project tracks your report under. If it cannot be filed, the screen
says so and you can try again.

### Split tap

On Android 13 and newer there is a **Split tap** switch in Settings, Touch interaction, and it is
**off** in this build. Turned on, the reader takes your fingers from Android itself and works out
every gesture from them, which is what makes split tap work: keep one finger resting on an item and
tap once or twice with another to press it, again and again, without lifting the first. Android's own
second-finger tap only works when both fingers are almost in the same place. It is off because it is
new and has not been on many phones yet; if touch starts doing the wrong thing after you turn it on,
turn it off again and tell us.

Turned on, the reader now gives your fingers back to Android when the app in front is a game or has
gone quiet, and takes them again when it is back in charge, so a tap in an app Nvidiator has stepped
back from reaches the app rather than the reader.

## Notifications

Settings, Speech, **Announce notifications** puts every notification the phone receives through the
reader. Each one is read with the app it came from first and then what it says - "Telegram: Sam: are
you free later" - on the lock screen and in the shade alike, because both arrive the same way. If you
have told Android to hide sensitive notification content, the content is not there to read, and you
hear the app name alone: knowing which app it was is what matters most when the content is hidden. A
toast, the small message an app draws on the screen itself, is read as it is and without an app name,
because it is already in front of you.

## My reports

Every report this phone has filed is in one place: **My reports**, on the main screen under Help.
Each ticket is a button that reads its reference, its subject, where it stands - open, fixed or
closed - and how many replies it has, newest first. If nothing has been filed from this phone yet,
the screen says so instead of showing an empty list.

Open one and you get the report as you sent it, its status, when it was filed, and every reply in
order, each headed with who wrote it and when. Your own replies read as "You, from the app"; a
developer's reply carries their name.

While a ticket is open there is a box at the bottom to add a reply. A reply from here reaches the
developers on that report, so it is worth keeping it to the point. Once the ticket is fixed or
closed the box closes and a sentence says to file a new report instead; anything you had typed is
kept in the box, and one button starts a new report with it already filled in, so nothing is
retyped.

Tickets belong to the phone, not to a name: a report filed from this phone appears here, and a
report from another phone does not, whatever you type in the name field. Reinstalling the app and
restoring it from a backup keeps them, because the app's installation id comes back with the
restore and registers again onto the same tickets. Clearing the app's data without a restore does
start a new installation, and the reports filed before that stay with the old one.

Restoring that backup onto a second phone carries the same identity with it, so both phones show
the same reports and take turns: whichever was used last holds the connection, and the other picks
it up again the next time it asks. That is fine if the second phone is a replacement. If you want
two separate lists, the app has to be installed fresh on the second phone rather than restored.
If the tracker cannot be reached, the screen says what happened and **Check again** tries again.

## Updates

Menu, Help, **Check for updates...**, or the button on the main screen. The screen shows the
installed version and the channel this install follows. The channel comes from the version string,
not from a setting: a version with a channel marker follows that channel and the quieter ones, and a
version with no marker counts as stable. This build's version is `0.2.2-dev.1+build.3`, which carries the dev
marker, so the line says **dev**. What that means in practice: a stable install takes the stable
builds, which are the ones with no marker in their version, and it refuses a beta or dev build
however that build is flagged on GitHub. Builds before this one were offered nothing at all while
every release was flagged as a pre-release, because that flag was being read as a gate on who
receives a build rather than as a label, and that is fixed here. That is why this one had to be
installed by hand.

**Check for updates** reports either the newest build on your channel or a version with **Download
and install** and **Skip this version**. Android asks once to allow Nvidiator to install apps before
it can hand the download to the installer. A skipped version is not offered again; the next one is.

An update downloads only what changed rather than the whole app: it is a fraction of the
download, and how big a fraction depends on how much changed. The update from build 6 to this build was
about 3 MB of the 89 MB app, so a fraction of it, and one that changes less is smaller. The first
install is always the full size, and when no patch applies the app downloads the whole thing
instead, so a large download after a skipped version is expected rather than something going wrong.

## Getting out

Three ways, in order of how much you want to keep:

- **Menu, Exit, Exit.** Nvidiator turns off, the accessibility service goes quiet, and your phone is
  back to no reader. Turn TalkBack on with the accessibility shortcut (hold both volume keys).
- **Menu, Exit, Exit to TalkBack.** One step, but only if the one-time `adb` permission was granted.
  The menu says which case you are in under the entry.
- **Nvidiator+Q twice** on a keyboard, or turn Nvidiator off in Android's Accessibility settings.

The volume-key shortcut always works, because Nvidiator never takes over the volume keys. Set it to
TalkBack before you start, so getting back is one gesture you already know.

## When something goes wrong

**No speech at all.** If no speech engine starts, Nvidiator plays an error sound and turns itself
off, so touch works normally again. It gives an engine that is still starting a minute before it does
that, and it does not do it at all while the phone is locked, because the engine cannot start there.
Turn TalkBack back on with the volume keys and check that a text-to-speech engine is installed.

**It says it is in core mode.** Core mode means NVDA's Python part did not start, usually right after
a reboot before the first unlock. Navigation and speech keep working with the built-in eSpeak voice
and add-ons are off. The message tells you so. The full reader comes back after the next unlock; if
it does not, open the menu and choose **Recovery**, remove the add-on that caused the trouble, and
choose **Reboot Nvidiator now**.

**Speech stops mid-session.** A speech engine that dies is restarted once. If it cannot be, Nvidiator
says so and switches to the built-in voice for the session, and your chosen voice is kept for next
time.

**Something is off and you are not sure what.** Menu, Tools, **Scan for problems** checks the reader
and fixes what it safely can: speech, storage, battery optimisation and notifications. It reports
what it fixed and what needs you, with a button to the exact settings screen.

**You want to know what was said.** Menu, Tools, **Speech viewer**, or swipe up then right, or
Nvidiator+F1: everything Nvidiator has spoken, newest at the bottom, with Clear and Close.

**You want the technical detail.** Menu, Tools, **View log**: the log, with Refresh and Copy log.

**The menu will not open over another app.** On some phones, notably Xiaomi, the overlay permission
is not enough. Allow Display pop-up windows while running in the background in the app's settings.
When the menu cannot be drawn over the app, it opens inside the app instead and says why.

## Three lines that were wrong in build 7

Three lines in build 7's own reference did not match its bindings. Reading the source for this page
turned them up, and they are fixed in the build after it. If you are on build 7, this page's own
gesture list above is right and the app's is wrong in these three places:

- The Tutorial (step 3) and Commands Quick Reference said **swipe up then down** switches between
  object mode and text mode. It opens the actions menu. **Three-finger double tap** switches mode.
- They said **three-finger swipe down** reads from here to the end. It scrolls the page forward.
  **Swipe down then up** reads from here to the end.
- The Keyboard list said **Nvidiator+L twice** spells the current item. No key runs Spell in that
  build. You can give it one in Input gestures.

## How this page was checked

It was written from the app's source at commit `ffb0128`, the build 7 release commit, and from the
app's own strings and default gesture and key tables, so the wording quoted here is the wording in
the app. It was **not run on a phone** for this page: no device or emulator was available. What a
device pass should confirm, and what to report if it differs:

- the order and exact text of the three dialogs on a first open;
- the Welcome dialog's text, and whether it opens after the first start;
- which multi-finger gestures your Android version actually delivers;
- that each screen's title is announced before its contents;
- that the Settings categories open and close as described.

If something here is wrong, that is worth a bug report: menu, Help, **Report a bug...**, and quote
this page.
