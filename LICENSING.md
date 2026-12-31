# Licensing

This file says what licence the distributed app is under, and why. It does not replace
[LICENSE](LICENSE): that file opens with a short statement about this repository, and the rest of it
is NVDA's own licence text, reproduced unchanged.

## The short version

The APK is distributed under the **GNU General Public License, version 3 or later**.

## Why v3 and not v2

Nvidiator is built on two bodies of GPL code with different version floors:

| Part | Licence | Where it comes from |
|---|---|---|
| NVDA's Python modules, sounds, wording and translations | GPL v2 **or later**, with NVDA's two exceptions | [LICENSE](LICENSE), from [nvaccess/nvda](https://github.com/nvaccess/nvda) |
| eSpeak NG, built into every APK (engine libraries and voice data) | **GPL v3 or later** | [espeak-ng/espeak-ng](https://github.com/espeak-ng/espeak-ng), built by `tools/build_espeak_android.sh` |
| Nvidiator's own Java and Python | GPL v2 or later | this repository |

GPL v2-or-later code can be taken to v3, but GPL v3 code cannot be taken back to v2. Combining
the two therefore gives a work that can only be distributed under **v3 or later**, and that is
the licence the APK ships under. NVDA's two exceptions travel with NVDA's code unchanged.

Nothing here asks anyone to relicense their own contribution: v3-or-later already includes v2
for the parts that were v2, so every existing contribution is compatible as it stands.

## eSpeak NG in the APK

eSpeak NG is not vendored in this repository. `tools/build_espeak_android.sh` fetches a pinned
tag, builds it, and writes `libespeak-ng.so` per ABI and `espeak-ng-data.zip`. Both are
gitignored and rebuilt by CI, so what is in any given APK is exactly what that script produced
from that tag. The script is the record of provenance.

eSpeak NG's own licence files are in its source tree (`COPYING`, `COPYING.APACHE`,
`COPYING.BSD2`, `COPYING.UCD`). If you distribute an APK, those terms apply to the eSpeak part.

## The Python packages Chaquopy bundles

Chaquopy installs these from PyPI when the APK is built; none is vendored in this repository, and
each is pinned to an exact version in `build.gradle` so the APK does not depend on the day it was
built. The pins are the record of what was tested. `docs/bundled-python.md` says why each one is
there.

| Package | Licence | Where it comes from |
|---|---|---|
| chardet | 0BSD | [chardet](https://pypi.org/project/chardet/) |
| fonttools | MIT | [fonttools/fonttools](https://github.com/fonttools/fonttools) |
| num2words | LGPL | [savoirfairelinux/num2words](https://github.com/savoirfairelinux/num2words) |
| arabic-reshaper | MIT | [arabic-reshaper](https://pypi.org/project/arabic-reshaper/) |
| python-bidi | LGPL | [python-bidi](https://pypi.org/project/python-bidi/) |
| soupsieve | MIT | [facelessuser/soupsieve](https://github.com/facelessuser/soupsieve) |
| PySocks | BSD | [Anorov/PySocks](https://github.com/Anorov/PySocks) |
| monotonic | Apache 2.0 | [atdt/monotonic](https://github.com/atdt/monotonic) |
| mistune | BSD 3-Clause | [lepture/mistune](https://github.com/lepture/mistune) |
| SpeechRecognition | BSD 3-Clause | [Uberi/speech_recognition](https://github.com/Uberi/speech_recognition) |

Two of them are LGPL: `num2words` and `python-bidi` at 0.4.2. The LGPL permits combining them with
this GPL v3 work, and their source is at the addresses above; the version that is actually in an
APK is the one named in `build.gradle`. Their transitive dependencies are pinned there as well
(`docopt`, `pluggy`, `standard-aifc`; `six` and `typing-extensions` were already bundled), so the
licence of what ships can be read off one file.

## The bundled add-ons

`src/main/assets/addonLibrary` holds third-party NVDA add-ons, redistributed under the licence
each of their authors gave them. They are NVDA add-ons and carry their own manifests,
documentation and copyright headers inside the package. If you redistribute an APK, those
notices travel with it. `library.json` records each one's licence and source.

`src/main/assets/addons` holds the one add-on written for this project, `youtubeSkip`, built by
`tools/make_default_addons.py`. It is Nvidiator's own code, so the licence above covers it, and its
plugin file says so in its header. NVDA's add-on manifest has no field for a licence, which is why
the statement is in the file rather than in `manifest.ini`.

## What is not covered

The `wx`, `audioop`, `nh3` and `winVersion` modules under `src/main/python` are written for this
project, not copied from wxPython, CPython or NVDA, so no third-party obligation attaches to
them. `src/main/python/configobj` is ConfigObj, BSD-3-Clause, and keeps its own header.
