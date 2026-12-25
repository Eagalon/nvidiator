#!/usr/bin/env python3
"""Keeps CHANGELOG.md and the README's "Latest changes" section in step with each other.

    python3 tools/changelog.py --write                      # rewrite the README section
    python3 tools/changelog.py --check                      # fail if anything has drifted
    python3 tools/changelog.py --check --tag v0.2.1+build.6  # also require that tag's entry

CHANGELOG.md is the record: one entry per published build, newest first, Keep a Changelog form.
The README's section is generated from the top of it, between the two CHANGELOG:START and
CHANGELOG:END markers, and is never edited by hand. --check fails, with a line starting
"::error::" for GitHub Actions, when the version in build.gradle has no entry, when the README
section does not match what the changelog says, or when the markers are missing.

A build that was withdrawn or never published says so after its date ("## [0.3.0] - 2026-12-24,
withdrawn"). It stays in the changelog, in its place in the timeline, but is left out of the
README summary: nothing was ever offered it, so it is not the latest change anyone got.

CI runs --check on every push and the publish job runs it with the tag it is about to create, so a
release without an entry cannot be published. See AGENTS.md and docs/update-channels.md.
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
CHANGELOG = os.path.join(ROOT, "CHANGELOG.md")
README = os.path.join(ROOT, "README.md")
BUILD_GRADLE = os.path.join(ROOT, "build.gradle")

START = "<!-- CHANGELOG:START"
END = "<!-- CHANGELOG:END -->"

# The summary in the README: this many builds, this many changes from each.
SUMMARY_BUILDS = 3
SUMMARY_CHANGES = 3

# "## [0.2.1+build.6] - 2026-12-24", and a note after the date says something about the build:
# "## [0.3.0] - 2026-12-24, withdrawn" for one that was withdrawn or never published, or the name a
# patch on an earlier build is known by: "## [0.2.1+build.10] - 2026-12-25, 0.2.1 build 9 patch 2".
ENTRY = re.compile(r"^## \[(?P<version>[^\]]+)\] - (?P<date>\d{4}-\d{2}-\d{2})(?P<note>,[^\n]*)?\s*$")
UNPUBLISHED = re.compile(r"withdrawn|never published", re.IGNORECASE)
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
	"October", "November", "December"]


def fail(message):
	print("::error::" + message)
	sys.exit(1)


def read(path):
	with open(path, encoding="utf-8") as handle:
		return handle.read()


def entriesOf(text):
	"""Every entry in the changelog, in the order they appear, with their bullets flattened."""
	entries = []
	lines = text.splitlines()
	i = 0
	while i < len(lines):
		match = ENTRY.match(lines[i])
		if not match:
			i += 1
			continue
		version, date = match.group("version"), match.group("date")
		note = (match.group("note") or "").strip(", ")
		bullets = []
		current = None
		i += 1
		while i < len(lines) and not ENTRY.match(lines[i]):
			line = lines[i]
			if line.startswith("- "):
				current = [line[2:].strip()]
				bullets.append(current)
			elif current is not None and line.strip() and not line.startswith("#"):
				current.append(line.strip())
			elif line.startswith("#"):
				current = None
			elif not line.strip():
				current = None
			i += 1
		entries.append({
			"version": version,
			"date": date,
			"note": note,
			"published": not UNPUBLISHED.search(note),
			"bullets": [" ".join(parts) for parts in bullets],
		})
	return entries


def firstSentence(text):
	"""The first sentence of a changelog bullet, for the README summary.

	The changelog says what a change was and why in one breath; the summary says what happened. The
	rest stays in CHANGELOG.md, which the summary links to. A bullet with no full stop is kept whole
	rather than cut in the middle of a sentence.
	"""
	end = text.find(". ", 40)
	if end < 0:
		return text
	return text[:end + 1]


def versionLabel(version, note=""):
	"""0.2.1+build.6 reads as 0.2.1 build 6, which is what the app says about itself.

	A build whose note names it - a patch on an earlier build, which keeps that build's name while its
	version carries a later build number - is called by that name instead. A note that only says the
	build was withdrawn or never published is not a name, so the version is used."""
	note = (note or "").strip()
	if note and not UNPUBLISHED.search(note):
		return note
	if "+" not in version:
		return version
	core, _, metadata = version.partition("+")
	if metadata.startswith("build."):
		return core + " build " + metadata[len("build."):]
	return core + " " + metadata


def dateLabel(date):
	year, month, day = (int(part) for part in date.split("-"))
	return "%d %s %d" % (day, MONTHS[month - 1], year)


def renderSummary(entries):
	"""The text that goes between the markers in the README."""
	chosen = [entry for entry in entries
		if entry["bullets"] and entry["published"]][:SUMMARY_BUILDS]
	out = [START + " - generated from CHANGELOG.md by tools/changelog.py --write; do not edit "
		"by hand -->"]
	for entry in chosen:
		out.append("")
		out.append("### " + versionLabel(entry["version"], entry["note"]) + " - " + dateLabel(entry["date"]))
		for bullet in entry["bullets"][:SUMMARY_CHANGES]:
			out.append("- " + firstSentence(bullet))
		rest = len(entry["bullets"]) - SUMMARY_CHANGES
		if rest > 0:
			out.append("- " + ("%d more change%s %s in CHANGELOG.md." % (
				rest, "" if rest == 1 else "s", "is" if rest == 1 else "are")))
	out.append("")
	out.append("The full list, with the date of each build and what was not verified in it, is in "
		"[CHANGELOG.md](CHANGELOG.md).")
	out.append(END)
	return "\n".join(out)


def sectionOf(text, path):
	start = text.find(START)
	end = text.find(END)
	if start < 0 or end < 0 or end < start:
		fail("%s has no %s ... %s section for the changelog summary" % (path, START, END))
	return text[start:end + len(END)]


def versionInBuildGradle():
	match = re.search(r'versionName\s*=\s*"([^"]+)"', read(BUILD_GRADLE))
	if not match:
		fail("no versionName in build.gradle")
	return match.group(1)


def main(argv):
	parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
	parser.add_argument("--write", action="store_true",
		help="rewrite the README's summary from the top of CHANGELOG.md")
	parser.add_argument("--check", action="store_true",
		help="fail if the README summary or the entry for this version is missing or stale")
	parser.add_argument("--tag", help="the release tag about to be published, v-prefixed")
	parser.add_argument("--version", help="the version that must have an entry, instead of build.gradle's")
	args = parser.parse_args(argv)
	if not args.write and not args.check:
		parser.error("nothing to do: pass --write or --check")

	entries = entriesOf(read(CHANGELOG))
	if not entries:
		fail("CHANGELOG.md has no entries")

	if args.write:
		text = read(README)
		current = sectionOf(text, "README.md")
		wanted = renderSummary(entries)
		if current == wanted:
			print("README.md already matches CHANGELOG.md")
		else:
			with open(README, "w", encoding="utf-8") as handle:
				handle.write(text.replace(current, wanted))
			print("Updated the README summary from the top of CHANGELOG.md")

	if args.check:
		version = args.version or (args.tag[1:] if args.tag and args.tag.startswith("v")
			else args.tag) or versionInBuildGradle()
		known = [entry["version"] for entry in entries]
		if version not in known:
			fail("no CHANGELOG.md entry for %s: add one before this is built or published "
				"(newest first, in Keep a Changelog form)" % version)
		current = sectionOf(read(README), "README.md")
		wanted = renderSummary(entries)
		if current != wanted:
			fail("the README's \"Latest changes\" section does not match CHANGELOG.md: run "
				"python3 tools/changelog.py --write and commit the result")
		print("CHANGELOG.md has an entry for %s and the README summary matches it" % version)


if __name__ == "__main__":
	main(sys.argv[1:])
