# The Python packages the APK bundles

The app runs Python through Chaquopy. Besides NVDA's own modules and the ones written here, it
installs a set of third-party packages, because add-ons from the store import them: an add-on that
imports something the app does not ship is turned off as a missing dependency, which is a bad
answer when the package could simply be there.

The list is the `pip { ... }` block in `build.gradle`. Three things keep it honest:

- **It is pinned.** Every line names an exact version. Without that, the same commit produces
  different APKs on different days: `python-bidi` published a release the day after this list was
  first added, and the next build of the same commit shipped it.
- **`addonAnalysis.PIP_MODULES` names the same packages**, by import name, and
  `tests/test_bundled_modules.py` fails if the two lists drift apart in either direction. That list
  is what tells the app an add-on's import is supported rather than missing.
- **`LICENSING.md` carries the licences**, in the same commit as the package, because the APK
  redistributes them.

## What each one is for

Found by scanning the add-on store for imports the app did not ship:

| Package | Import name | What add-ons use it for |
|---|---|---|
| chardet | `chardet` | Guessing a text file's encoding before reading it |
| fonttools | `fontTools` | Reading and writing font files, including braille tables |
| num2words | `num2words` | Spelling a number out as words in a language |
| arabic-reshaper | `arabic_reshaper` | Shaping Arabic letters for display |
| python-bidi | `bidi` | Putting a bidirectional line in visual order |
| soupsieve | `soupsieve` | The CSS selector engine under BeautifulSoup |
| pysocks | `socks` | A SOCKS proxy, used with `requests` and `socket` |
| monotonic | `monotonic` | A clock that does not jump when the system time does |
| mistune | `mistune` | Markdown to HTML, for add-on documentation |
| SpeechRecognition | `speech_recognition` | Sending audio to a speech service and getting text |

Two of the pins are older than the newest release, and both for a reason the build found:

- `python-bidi` is 0.4.2. From 0.5.0 it is a compiled Rust extension with no pure-Python wheel, and
  Chaquopy's index carries no Android build of it, so a newer pin cannot resolve. 0.4.2 is the last
  pure-Python release and gives add-ons the same `bidi.algorithm.get_display()` call.
- `num2words` is 0.5.6 and `SpeechRecognition` is 3.11.0. Every newer release of each needs
  `docopt`, `standard-aifc` or `audioop-lts`, and Chaquopy's index carries none of the three, so an
  unpinned build silently backtracked to these. SpeechRecognition 3.11.0 is from 2023 and was in
  the APK nobody had chosen it. The pins say which versions ship, and this says why they are the
  ones that can.

## Two of them reach the network, and one carries audio

`pysocks` and `SpeechRecognition` are not like the others, and an add-on that imports them should be
understood that way.

- `pysocks` is a SOCKS proxy client. It reaches the network only where the add-on already could:
  `requests`, `urllib3`, `trio`, `h2` and `hpack` are bundled, so an add-on could make requests
  before this change.
- `SpeechRecognition` is the one to be plain about: calling it sends recorded audio to a remote
  service - Google's, Whisper's, or whatever endpoint the add-on points it at - and gets text back.
  Bundling it means an add-on can do that without shipping its own client, and a person using that
  add-on is sending their voice off the device. Nothing in the app does this on its own; the
  package is there for add-ons that ask for it.

Neither package is granted anything by being bundled: an add-on still runs inside the app's own
process and under its permissions. What changes is that the capability is present rather than
missing.

## Adding another one

1. Find it by scanning the store's add-ons for imports the app does not ship.
2. Pin it, with its transitive dependencies, in `build.gradle`.
3. Add its import name to `PIP_MODULES` in `src/main/python/nvidiator/addonAnalysis.py`.
4. Add it and its licence to `LICENSING.md`, in the same commit.
5. Run `python3 tests/test_bundled_modules.py`.
