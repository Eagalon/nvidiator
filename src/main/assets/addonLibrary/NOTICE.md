# The add-on bundled in the APK

One bundle ships inside the app so that a new user has a working add-on from the first start with
no network: Navigation Sound Effects, which is what makes the reader sound like NVDA.

It is other people's work, redistributed here unmodified. Its own licence governs it, and this
repository's licence does not replace it.

| Add-on | Version | Author | Licence | Source | SHA-256 |
| --- | --- | --- | --- | --- | --- |
| navSounds | 2.3.0 | Ahmed Samy | GPL v2 | https://github.com/ahmedthebest31/navsounds | `961900f1015393229cf50cf9fa5bb59f607ccb4f19ad2249bf9143d6a502406c` |

## Where the rest went

Until build 2 of the 0.2.2 line, this folder held 23 bundles, about 42 MB of the APK. The other 22
now live in their own repository, `https://github.com/Eagalon/nvidiator-addons`, with the same
table, and the app reads them from there as a second catalogue source. The APK keeps only what a
first run needs.

## How this was checked

The file was hashed before it was bundled and that hash is recorded here. NV Access's own catalogue
(`https://nvaccess.org/addonStore/en/all/latest.json`) publishes the same version, and the recorded
hash is the catalogue's, so the bundled bytes are the published bytes.

`tests/test_addon_library.py` re-checks the file against the hash recorded in `library.json` on
every run, so a file that changes, goes missing or is swapped fails the build. It also checks that
nothing on disk is missing from `library.json` and that every bundle has a row in this file.

Adding an add-on to this library means adding a row here at the same time.
