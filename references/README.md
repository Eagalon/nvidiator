# References

Three upstream source trees this project studies: the screen reader Nvidiator is measured
against, and two other attempts to take Android accessibility somewhere NVDA-shaped.

They are **git submodules**, not vendored copies. Nothing from them is in this repository's
history, and `git clone` alone does not fetch them. To materialise them:

```sh
git submodule update --init --recursive
```

The app does not need them. A plain clone builds Nvidiator exactly as before; these trees are
for reading, comparing and stealing ideas from.

## Why submodules and not a copy

Together the three trees are about 300 MB of source (290 MiB, measured at the pinned commits: 59, 68 and 163 MiB). Vendored into this repository
that is permanent: every clone pays for it, every `git log` on a file carries it, and it cannot
be removed later without rewriting history. A submodule records a commit hash instead, so the
repository stays small and the exact tree is still reproducible.

## What each one is

| Path | Upstream | Pinned commit | Licence |
|---|---|---|---|
| `references/talkback` | https://github.com/google/talkback | `229212fdf5842191d0a93fc95d9ca1423b346866` | Apache 2.0 |
| `references/backtalk` | https://github.com/trypsynth/backtalk | `b145995487c19289d2b94b1c67dc0e81596f98e1` | Apache 2.0 |
| `references/SandFly` | https://github.com/aaron-gh/SandFly | `67dfba7590cf9c56bb9f688342f3b5350c2bc33c` | Apache 2.0 |

- **talkback** is Google's own Android screen reader, the thing every Android user has by
  default and the behaviour Nvidiator has to live alongside. It is the reference for what an
  accessibility service can and cannot do on the platform.
- **backtalk** is an independent attempt at a screen reader with a different architecture.
- **SandFly** is a TalkBack-derived screen reader with its own additions.

Each is pinned to the commit it was taken at, not to a moving branch, so the trees these notes
describe stay the trees anyone else gets.

## Licensing

All three are Apache License 2.0. Their own `LICENSE` files are in each tree and are not
modified. Apache 2.0 is compatible with the GPL version 3 or later that this project is
distributed under (see [../LICENSING.md](../LICENSING.md)), because Apache 2.0 is
GPLv3-compatible and carries no further restriction that GPLv3 forbids.

Nothing in this repository copies code out of these trees. If that changes, the Apache 2.0
notices from the file concerned travel with the copy, and this file records it.

## Updating a pin

```sh
cd references/talkback
git fetch origin
git checkout <new-commit>
cd ../..
git add references/talkback
```

Then say in the commit message why the pin moved. A pin that changes without a reason is a pin
nobody can trust.
