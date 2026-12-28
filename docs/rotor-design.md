# The rotor: a design

Design only. Nothing here is built.

The rotor is one gesture that changes what the next and previous swipes walk through, and says
which way it is set. It is the last item in `plan-polish.md` because it is the only piece that
touches every screen, and because it is a navigation model rather than a gesture.

The word is the owner's, and it is worth keeping: NVDA has no rotor, Android has nothing like it,
and TalkBack builds its own version as "reading controls". VoiceOver's rotor is the model most
people have met.

## What it is not

- Not a menu of commands. The NVDA menu already is one, and a rotor that lists commands is a second
  menu with worse feedback.
- Not quick navigation. Quick nav already exists on a hardware keyboard (`NvidiatorService.quickNav`,
  keys h, k, b, e, x, c, r, l, i, g, d, f, t). The rotor is the same idea for a phone held in one
  hand, with no keyboard, and it must use the same predicates so the two can never disagree.
- Not the settings ring. `ringNext`, `ringUp` and their gestures already exist and they change rate,
  pitch and volume. The commands here are `rotorNext` and `rotorPrevious`, and the settings ring is
  left alone.

## The categories, and why those

| Category | What a swipe then walks | Where the answer comes from |
| --- | --- | --- |
| Item (default) | every stop, as today | `Nodes.stops` |
| Character | the text of the focused node, a character at a time | `moveText`, MOVEMENT_GRANULARITY_CHARACTER |
| Word | the same, a word at a time | `moveText`, MOVEMENT_GRANULARITY_WORD |
| Line | the same, a line at a time | `moveText`, MOVEMENT_GRANULARITY_LINE |
| Heading | headings only | `matchesQuickNav("heading", ...)` |
| Link | links only | `matchesQuickNav("link", ...)` |
| Form field | edits, check boxes, switches, combo boxes, sliders, buttons | `matchesQuickNav("formfield", ...)` |
| Button | buttons and toggle buttons | `matchesQuickNav("button", ...)` |
| List | lists | `matchesQuickNav("list", ...)` |
| List item | items of a list | `matchesQuickNav("listitem", ...)` |
| Graphic | images | `matchesQuickNav("graphic", ...)` |
| Table | tables | `matchesQuickNav("table", ...)` |
| Landmark | page regions | `matchesQuickNav("landmark", ...)` |
| Window | the app's other windows | the same walk `FlowLogic.windowAfter` already does for two-pane Settings |

Each one is answerable from something the app already reads off a node: its role string, `isHeading`,
`isEditable`, `isCheckable`. None of them needs a capability Android does not expose. And each one is
a thing a person actually does on a phone: skim a page's headings, find the links, reach the fields,
get out of a list, move to the other pane.

What is deliberately absent:

- **Paragraph.** The platform has MOVEMENT_GRANULARITY_PARAGRAPH, but `moveText` walks character,
  word and line only, and node support for paragraph movement is uneven. It can be a category later
  at the cost of teaching `moveText` one more granularity. It is not in the first version.
- **Media controls, "same type as the current item", sounds.** No reliable role for the first, a
  filter that is hard to explain for the second, and the third is not navigation.
- **Per-app categories, or categories a person adds.** A rotor that behaves differently per app is
  a rotor nobody can predict.

The list is long enough to be useful and short enough to turn through in one twist. If it turns out
to be too long in the hand, the order matters more than the set: Item, then the text granularities,
then headings and links, then the form kinds, then windows.

## Entered and left how

There is no mode. Turning is a gesture, and what it changes is one piece of state: which category
the next swipe walks. Nothing is entered, so nothing has to be left, and nobody can be stuck in it.
The category is spoken every time it changes, so it is never invisible.

- **The gesture is a two-finger rotation.** Every other shape is already taken:

  | Shape | Already means |
  | --- | --- |
  | one finger, four directions | next, previous, up, down (and their diagonals: clear edit, paste, actions, say all, menu, back, home, and so on) |
  | two fingers, both moving the same way | a scroll, handed to the app by `Fingers.twoFingers` |
  | two-finger tap, double tap, triple tap | stop, menu, symbol level |
  | three-finger tap, double tap, triple tap | menu, touch mode, speech mode |
  | three-finger swipes | scroll forward and back, next and previous word |
  | four-finger tap, double tap | input help, console |
  | four-finger swipes | top, bottom, status bar, navigation bar |

  Two fingers moving in *opposite* directions is the one shape that currently does nothing in the
  reader: `Fingers.twoFingers` sends it to `passThrough()`, which hands the touch to the app. That is
  exactly the shape of a rotation, and it is what VoiceOver uses.

- **A quarter turn per step** (about 45 degrees of angle between the two contact points around their
  midpoint). Less than that is not a step and passes through untouched, so a pinch, a small twist, or
  a two-finger scroll in an app still reaches the app.
- **Direction decides:** clockwise is the next category, anticlockwise the previous one, and the list
  wraps.
- **It is a gesture like any other**, so it appears in Input Gestures with a label and can be
  unbound or moved. That matters for the one real cost of this choice: in a map or a photo app, a
  two-finger rotation rotates the map or the photo today. With the rotor on, a deliberate quarter
  turn changes category instead. A person who wants that rotation back unbinds the gesture, which is
  one entry in a screen that already exists, rather than a special case in the code.
- **It does not survive a restart.** The category resets to Item when the reader starts. A mode that
  is remembered across sessions is a mode somebody meets by surprise days later.

## Reading while turning

The rotor has to be usable with the ears only, and that sets three rules.

1. **A step speaks the category name and nothing else**, and interrupts whatever was speaking.
   Turning is the person choosing; the item can wait.
2. **Steps that come fast are not all spoken.** A step within 300 ms of the last one replaces it in
   the speech queue instead of adding to it, so a fast twist says the name of the category it landed
   on, not the six it passed through. One `postDelayed`, not a queue.
3. **400 ms after the last step, or as soon as the fingers lift, the item is read**: the same phrase
   the next swipe would say, in the direction last turned, preceded by the category when it is not
   Item. If the filter finds nothing, it says so plainly ("no headings") rather than staying silent,
   which is what `quickNavNone` already does for the keyboard.

Turning does not move focus. VoiceOver's rotor jumps to the first matching item as you turn; here the
navigator stays where it is, because moving a blind person's place on the screen without a swipe is
the one thing a navigation model must not do. The swipe after the turn is what moves.

## How it sits with the existing gesture layer

The path a touch takes today, and where the rotor joins it:

```
MotionEvent -> Fingers (Android 13+, one and two fingers) -> Out.gesture(key)
            -> GestureMap (key -> command) -> NvidiatorService command
            -> Nodes.stops(root) -> the stop the swipe lands on
```

- **Fingers** gains a rotation classifier in `twoFingers`: it already keeps a path with times and
  both contact points, so the angle change is arithmetic. It reports through the existing
  `Out.gesture(key)`, with the keys `2fingerRotateRight` and `2fingerRotateLeft`. A rotation that
  turns past the threshold and then translates is still a rotation, because the person has already
  turned.
- **GestureMap** gains those two keys in `GESTURES` with labels ("Two-finger rotate right"), and the
  commands `rotorNext` and `rotorPrevious` in `COMMANDS`, so the Input Gestures screen lists them
  with no new screen. Defaults: rotate right is `rotorNext`, rotate left is `rotorPrevious`.
- **One predicate, two front ends.** The rotor's filter is `matchesQuickNav(kind, role, node)`, the
  function the keyboard's quick nav already uses, and its web fallback is
  `FlowLogic.htmlElement(kind)` through `quickNavFurther`. So "next heading" means the same thing
  whether it came from `h` or from the rotor.
- **`textMode` stops being its own state.** Today three-finger double tap flips `textMode`, which
  turns next and previous into character moves and up and down into line moves. Under the rotor that
  is the Character category (and Word, and Line) with the same `moveText` calls underneath, so
  `textMode` becomes a view of the category instead of a second flag that can disagree with it. The
  gesture keeps working and says the same words.
- **The stops cache is untouched.** `Nodes.stops` already caches the list by root and generation;
  the rotor filters the cached list and never rebuilds the tree.
- **Object navigation, quick nav's keys, and add-on gestures are untouched.** A category changes
  which stops count, never what the tree is.

## When TalkBack is also running

Android binds touch exploration to one accessibility service. Several services can be enabled at
once, but the raw touches, and therefore the gestures, go to the one that holds the binding. A
second service gets events and no gestures, and TalkBack has its own reading controls on the same
screen. So with TalkBack on, the rotor either does nothing or fights a second model of the same
gesture.

The design does not fight for the binding. On service start, and again whenever the window changes,
the service asks `AccessibilityManager` for the enabled services and looks for TalkBack
(`com.google.android.marvin.talkback`). If it is there:

- the rotor's touch gesture is not armed, and the app does not pretend it is;
- the first attempt to turn says, in the app's own voice, that TalkBack is on as well and that two
  readers cannot share the touch screen, so the rotor stays off until one of them is turned off;
- the keyboard commands still work, because hardware keys reach the app whatever the binding is;
- if TalkBack is switched on mid-session, the next turn says the same thing once, instead of
  half-working.

No prompt to disable TalkBack, no attempt to take the binding back. The fact is stated and the
choice stays with the person, which is how the app treats every other accessibility conflict.

## What it costs

Size L, as `plan-polish.md` says, and the risk sits in one file.

| Part | Work | Size |
| --- | --- | --- |
| Rotation classifier in `Fingers`, with unit tests for scroll, pinch, twist and twist-then-scroll | the risky part: it is the file every gesture passes through, and a classifier that fires too easily turns a two-finger scroll into a category change | M |
| Two gesture keys, two commands, labels and strings | `GestureMap`, Input Gestures, translations | S |
| The category model and its filter | reuses `matchesQuickNav` and `FlowControl.htmlElement`; new is only the list, the index and "no headings" wording | M |
| Speech: interrupt, replace within 300 ms, settle at 400 ms, read the item | `NvidiatorService`, on the existing speech queue | S |
| `textMode` folded into the category | one flag removed, one derived view added | S |
| TalkBack detection and its one sentence | `AccessibilityManager`, once per window change | S |
| Docs | this file, and the touch section of `getting-started.md` | S |
| Device check | see below | M |

What it does not cost: no new permission, no battery cost beyond one `postDelayed` per turn, no
change to object navigation, no change to add-ons, and no change to the stops cache.

**How it can be checked on the emulator.** The app keeps a speech history (`SpeechHistory`), so the
rotor's announcements are text a device check can read back rather than a voice nobody can hear. The
check turns the rotor through two categories and asserts the history holds both names and then the
item. That needs one small addition outside the rotor: a door target that dumps the speech history.
Without it the rotor can only be checked by ear, and by ear is how the last four harness failures
happened.

## Open questions for the owner

1. Rotation on by default, or off until it is wanted? On is the VoiceOver habit; off protects map and
   photo rotation.
2. Does the category stay when the screen changes? The design says it stays, because skimming
   headings across a page and then a new page is one task.
3. Does Window belong in the same list as the element kinds, or is it a keyboard command only? It is
   in the table above because two-pane Settings is the case a phone user meets most.
4. The wording of the category names in speech, which are the same words as the quick nav kinds and
   the same words the settings screen will need.
