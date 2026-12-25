"""Desktop tests for the changelog rule: the changelog, the README summary, and the release gate.

python3 tests/test_changelog.py

Checks that the README's "Latest changes" section is exactly what tools/changelog.py generates from
the top of CHANGELOG.md, that the version build.gradle carries has an entry, that a build which was
withdrawn or never published stays out of the summary, and that --check refuses a version with no
entry. The last of those is the rule in AGENTS.md made mechanical: a release without an entry is a
mistake, and this is where the mistake is caught.
"""
import importlib.util
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
spec = importlib.util.spec_from_file_location("changelog", os.path.join(ROOT, "tools", "changelog.py"))
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


def checkTrue(label, got):
	check(label, bool(got), True)


# --- how a version and a date are said ---------------------------------------------------------

check("a build reads as a build", c.versionLabel("0.2.1+build.6"), "0.2.1 build 6")
check("a plain version is left alone", c.versionLabel("0.3.0"), "0.3.0")
check("a channel marker is left alone", c.versionLabel("0.3.0-beta.2+build.7"), "0.3.0-beta.2 build 7")
check("a build whose note names it is called by that name", c.versionLabel("0.2.1+build.10", "0.2.1 build 9 patch 2"), "0.2.1 build 9 patch 2")
check("a withdrawn note is not a name", c.versionLabel("0.3.0", "withdrawn"), "0.3.0")
check("a date reads as a date", c.dateLabel("2026-12-24"), "24 December 2026")
check("a single-digit day loses its zero", c.dateLabel("2026-01-05"), "5 January 2026")

# --- what a bullet says in the summary ----------------------------------------------------------

check("a bullet keeps its first sentence",
	c.firstSentence("The braille keyboard types the dot the key shows. The keys were laid out "
		"across the rows while everything else read them down the columns."),
	"The braille keyboard types the dot the key shows.")
check("a bullet with no full stop is kept whole",
	c.firstSentence("Nothing was ever offered it"), "Nothing was ever offered it")
check("a full stop early in a bullet is not a sentence end",
	c.firstSentence("Version 0.2.1 is here and this sentence carries on for a while. Then another."),
	"Version 0.2.1 is here and this sentence carries on for a while.")

# --- reading a changelog ------------------------------------------------------------------------

SAMPLE = """# Changelog

Some preamble that is not an entry.

## [0.2.1+build.6] - 2026-12-24

Pre-release candidate.

### Added
- Report a bug and Send feedback.
- Check for updates, once on launch at most every six hours.

## [0.3.0] - 2026-12-24, withdrawn

Published and deleted the same day.

## [0.2.1+build.5] - 2026-12-24, never published

Overtaken by the next build.

### Added
- A change nobody was offered.

## [0.2.1+build.4] - 2026-12-24

### Fixed
- A slider keeps its value for add-ons.
- A table cell says where it is.
- Braille punctuation is announced correctly.
- Single-letter navigation says what it means.
- Chat ticks are reported honestly.
"""

entries = c.entriesOf(SAMPLE)
check("every entry is read", [e["version"] for e in entries],
	["0.2.1+build.6", "0.3.0", "0.2.1+build.5", "0.2.1+build.4"])
check("a wrapped bullet is joined", entries[0]["bullets"],
	["Report a bug and Send feedback.", "Check for updates, once on launch at most every six hours."])
check("a withdrawn build is marked", entries[1]["published"], False)
check("a never-published build is marked", entries[2]["published"], False)
check("a published build is not marked", entries[0]["published"], True)

summary = c.renderSummary(entries)
checkTrue("the summary starts with its marker", summary.startswith(c.START))
checkTrue("the summary ends with its marker", summary.endswith(c.END))
checkTrue("the summary has build 6", "### 0.2.1 build 6 - 24 December 2026" in summary)
checkTrue("a withdrawn build is kept out of the summary", "0.3.0" not in summary)
checkTrue("a never-published build is kept out of the summary", "build 5" not in summary)
check("only the published builds reach the summary", summary.count("### "), 2)
checkTrue("a long entry says how many are left", "2 more changes are in CHANGELOG.md." in summary)
checkTrue("the summary links the full changelog", "[CHANGELOG.md](CHANGELOG.md)" in summary)

# --- the repository as it stands ----------------------------------------------------------------

here = c.entriesOf(c.read(c.CHANGELOG))
version = c.versionInBuildGradle()
checkTrue("CHANGELOG.md has an entry for the version in build.gradle (%s)" % version,
	version in [entry["version"] for entry in here])
check("the README summary is what the changelog generates", c.sectionOf(c.read(c.README), "README.md"),
	c.renderSummary(here))
checkTrue("the newest entry is the one being built", here[0]["version"] == version)
check("the README shows three builds", c.sectionOf(c.read(c.README), "README.md").count("### "), 3)


def refuses(argv):
	try:
		c.main(argv)
	except SystemExit as exit:
		return exit.code != 0
	return False


checkTrue("a version with no entry is refused", refuses(["--check", "--version", "9.9.9"]))
checkTrue("a tag with no entry is refused", refuses(["--check", "--tag", "v9.9.9"]))
checkTrue("the current version passes", not refuses(["--check"]))

if fails:
	print("\n%d check(s) failed" % fails)
else:
	print("\nAll checks passed")
sys.exit(1 if fails else 0)
