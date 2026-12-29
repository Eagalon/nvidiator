#!/usr/bin/env python3
"""Renders the release announcement the tracker bot posts, from a template kept in this repository.

    python3 tools/announcement.py --tag v0.2.1+build.10 --url https://github.com/.../releases/tag/...
    python3 tools/announcement.py --tag v0.3.0-beta.1 --check

Why it lives here: the tracker bot is repo-agnostic and must not carry Nvidiator's wording, channels
or rules. The publish job renders this file and puts the result in the release body between the two
markers below, and the bot posts whatever is between them, verbatim. A repository without those
markers gets the bot's own plain wording, which is what every other repository uses.

The channel decides three lines, and none of them is typed by hand:

  - the headline says whether this is something to try or a release to install;
  - the channel line names the channel and whether it is a full release;
  - the update line says the app offers this channel's updates itself.

The channel itself comes from the version, exactly as the app works it out (the prerelease part of
versionName), so the announcement cannot describe a different channel from the one the build is on
and the one its signing key belongs to. If the GitHub pre-release flag disagrees with the version,
the version wins - it is what the app reads - and --check reports the disagreement so the release can
be fixed rather than announced wrongly.
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "src", "main", "python"))

from nvidiator.updateClient import channelOf, parseVersion  # noqa: E402

TEMPLATE = os.path.join(ROOT, "docs", "release-announcement-template.md")
CHANGELOG = os.path.join(ROOT, "CHANGELOG.md")

#: The markers the tracker bot looks for in a release body. It posts what is between them verbatim
#: and adds nothing, so the block has to carry the channel, the link and what changed in our words.
#: One block per body: given two, the bot takes the first, so the workflow writes exactly one.
START = "<!-- tracker:announce -->"
END = "<!-- /tracker:announce -->"

#: The bot truncates a longer block by dropping whole lines, so this is checked here instead.
MAX_CHARS = 3800

#: What a person is told about the channel they are on. The first line says what the build is; the
#: last says where its updates come from, which is the channel's own path and nothing else.
CHANNELS = {
	"stable": {
		"line": "This is a full release, not a pre-release.",
		"install": "Install it when you are ready. It has been through the release candidate before this.",
		"out": "",
		"update": "This is the stable channel. Your build takes updates from the stable channel only, "
			"and the app offers them itself: menu, Check for updates.",
	},
	#: A build on the stable version line published as a pre-release. The version carries no marker,
	#: so the app names this release by its flag (`releaseChannel`), but that is our own bookkeeping
	#: and not something to say to a person: there is no rc marker in the build, and calling it a
	#: release candidate tells a reader something that is not true of it. What is true is said here.
	"stable-prerelease": {
		"line": "This is a pre-release of %s, not a full release.",
		"install": "This is a test build: install it if you want to try the new work, and tell us what breaks.",
		"out": " to try",
		# The channel ladder is already one of the what's-new lines above, so it is not said twice.
		"update": "It becomes the stable build when it is promoted.",
	},
	"rc": {
		"line": "This is a release candidate: a pre-release, not a full release.",
		"install": "This is a test build: install it if you want to try the new work, and tell us what breaks.",
		"out": " to try",
		"update": "This is the release candidate channel. Your build takes updates from this channel "
			"and the stable one, and the app offers them itself: menu, Check for updates.",
	},
	"beta": {
		"line": "This is a beta build: a pre-release, not a full release.",
		"install": "This is a test build: install it if you want to try the new work, and tell us what breaks.",
		"out": " to try",
		"update": "This is the beta channel. Your build takes updates from the beta, release candidate "
			"and stable channels, and the app offers them itself: menu, Check for updates.",
	},
	"dev": {
		"line": "This is a dev build: the newest work, before any of it is settled.",
		"install": "This is a test build: install it if you want to try the new work, and tell us what breaks.",
		"out": " to try",
		"update": "This is the dev channel. Your build takes updates from every channel, and the app "
			"offers them itself: menu, Check for updates.",
	},
}

#: Every announcement ends with this, because it is a fact about the keys rather than about one
#: build: each channel has its own APK signing key, so Android treats them as different apps and
#: will not replace one with another. Moving channel is a fresh install, not an update, and nothing
#: in an announcement may suggest that the app can do it for you.
SWITCH_LINE = ("Moving to another channel is a fresh install, not an update: each channel has its own "
	"signing key, so Android will not replace one channel's app with another's.")

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
	"October", "November", "December"]

MAX_CHANGES = 5


def dateLabel(date):
	year, month, day = (int(part) for part in date.split("-"))
	return "%d %s %d" % (day, MONTHS[month - 1], year)


def labelOf(version):
	"""How the build is named when the changelog entry carries no name of its own.

	0.2.1+build.10 is "0.2.1 build 10"; a candidate keeps its channel, "0.2.2 rc 1", because the
	channel is the thing a person needs to hear and the build number is metadata."""
	core = re.match(r"^(\d+\.\d+\.\d+)", version).group(1)
	m = re.match(r"^\d+\.\d+\.\d+-([0-9A-Za-z.-]+)(?:\+|$)", version)
	if m:
		return core + " " + " ".join(part for part in m.group(1).split(".") if part)
	b = re.search(r"\+build\.(\d+)", version)
	return core + (" build " + b.group(1) if b else "")


def entryOf(version, changelog=CHANGELOG):
	"""The changelog entry for this version: its date, its name if it has one, and its bullets."""
	with open(changelog, encoding="utf-8") as f:
		lines = f.read().splitlines()
	head = re.compile(r"^## \[(?P<version>[^\]]+)\] - (?P<date>\d{4}-\d{2}-\d{2})(?P<note>,[^\n]*)?\s*$")
	for i, line in enumerate(lines):
		m = head.match(line)
		if not m or m.group("version") != version:
			continue
		note = (m.group("note") or "").strip(", ")
		bullets = []
		current = None
		for rest in lines[i + 1:]:
			if head.match(rest):
				break
			if rest.startswith("- "):
				current = [rest[2:].strip()]
				bullets.append(current)
			elif current is not None and rest.strip() and not rest.startswith("#"):
				current.append(rest.strip())
			else:
				current = None
		return {"date": m.group("date"), "note": note,
			"bullets": [" ".join(parts) for parts in bullets]}
	return None


def summary(text):
	"""One line for the announcement: the bold lead-in when the changelog has one, else a sentence.

	The changelog and the release notes both lead with "**What changed.** why it matters", which is
	exactly the shape a person reads in a chat message; the reason stays in the release notes."""
	if text.startswith("**"):
		end = text.find("**", 2)
		if end > 2:
			head = text[2:end].strip().rstrip(":.-")
			if head:
				return head[0].upper() + head[1:]
	end = text.find(". ", 40)
	return text if end < 0 else text[:end + 1]


def bulletsOfNotes(path):
	"""The one-line items of a release-notes file: its "- **What changed.** why" bullets.

	The release notes are written for a person, one bold line per change, which is the shape a chat
	message wants; the reasons stay in the notes. This is preferred over the changelog, whose bullets
	are longer, and the changelog is the fallback when a release has no notes file."""
	if not path or not os.path.isfile(path):
		return []
	items = []
	with open(path, encoding="utf-8") as f:
		for line in f:
			line = line.strip()
			if line.startswith("## ") and items:
				# The section after the changes (Thanks, what to know before installing) is not a
				# list of changes, and its bullets would read as if it were.
				break
			if not line.startswith("- **"):
				continue
			end = line.find("**", 4)
			if end < 0:
				continue
			items.append(line[2:end + 2])
	return items


def render(tag, url, prerelease=None, notes=None, changelog=CHANGELOG, template=TEMPLATE, date=None):
	"""The announcement for a release tag, as the bot will post it.

	The channel is the one the app would work out for this release: the version's own marker, and -
	when the version carries none - the GitHub pre-release flag, which is what puts a candidate build
	on the rc channel. The version wins when the two disagree, because it is what the app reads and
	what the signing key belongs to."""
	version = tag[1:] if tag.startswith("v") else tag
	if parseVersion(version) is None:
		raise SystemExit("::error::%r is not a version this app can read, so it cannot be announced." % tag)
	channel = channelOf(version)
	# The channel the version names decides who this build is for and which key signed it. A build on
	# the stable line that is published as a pre-release keeps that channel and gets its own words:
	# the flag holds it back, it does not move it to another channel.
	wording = "stable-prerelease" if channel == "stable" and prerelease else channel
	if wording not in CHANNELS:
		raise SystemExit("::error::%r is on channel %r, which has no announcement." % (tag, channel))
	core = re.match(r"^(\d+\.\d+\.\d+)", version).group(1)
	entry = entryOf(version, changelog)
	if entry is None:
		raise SystemExit("::error::CHANGELOG.md has no entry for %s, so there is nothing to announce." % version)
	label = entry["note"] or labelOf(version)
	items = bulletsOfNotes(notes) or entry["bullets"]
	changes = "\n".join("- " + summary(b) for b in items[:MAX_CHANGES])
	rest = len(items) - MAX_CHANGES
	if rest > 0:
		changes += "\n- %d more change%s in the release notes." % (rest, "" if rest == 1 else "s")
	# The date the announcement carries is the day the release is published, given by whoever
	# publishes it. It used to be the changelog entry's date, which is the day the entry was written:
	# build 3's entry was written on 28 December and the release went out on the 29th, so every
	# announcement named a day that was not the day it appeared.
	if not date:
		raise SystemExit("::error::the announcement needs the date the release is published, "
			"--date YYYY-MM-DD. The changelog's date is the day its entry was written, not the day "
			"the release went out, and build 3's announcement said 28 December for a release "
			"published on the 29th.")
	with open(template, encoding="utf-8") as f:
		text = f.read()
	words = CHANNELS[wording]
	for key, value in {
		"{{label}}": label,
		"{{out_word}}": words["out"],
		"{{channel_line}}": words["line"] % core if "%s" in words["line"] else words["line"],
		"{{changes}}": changes,
		"{{install_line}}": words["install"],
		"{{date}}": dateLabel(date),
		"{{url}}": url,
		"{{update_line}}": words["update"],
		"{{switch_line}}": SWITCH_LINE,
	}.items():
		text = text.replace(key, value)
	return channel, text.strip() + "\n"


def body(notes, announcement):
	"""The release body: the notes as written, then the announcement between its markers."""
	return notes.rstrip() + "\n\n" + START + "\n" + announcement + END + "\n"


def announcementOf(bodyText):
	"""The announcement inside a release body, or None when the repository did not supply one."""
	m = re.search(re.escape(START) + r"\n(.*?)\n?" + re.escape(END), bodyText or "", re.S)
	return m.group(1).strip() + "\n" if m else None


def main(argv=None):
	ap = argparse.ArgumentParser(description="Render the release announcement for a tag.")
	ap.add_argument("--tag", required=True, help="the release tag, v<versionName>")
	ap.add_argument("--url", default="", help="the release's own URL")
	ap.add_argument("--notes", help="the release notes file to put the announcement after")
	ap.add_argument("--out", help="write the release body here (notes plus the announcement)")
	ap.add_argument("--prerelease", help="true or false, the GitHub flag, for the disagreement check")
	ap.add_argument("--date", required=True,
		help="the date this release is published, YYYY-MM-DD, in UTC: what the announcement says")
	ap.add_argument("--check", action="store_true", help="render and validate, but write nothing")
	args = ap.parse_args(argv)
	flag = None if args.prerelease is None else args.prerelease.strip().lower() == "true"
	channel, text = render(args.tag, args.url, prerelease=flag, notes=args.notes, date=args.date)
	if flag is not None:
		# The version decides the channel: it is what the app reads, and it is what the signing key
		# belongs to. The only disagreement that is wrong is a build on a channel being shown as a
		# full release; a stable-line build shown as a pre-release is the case this release is.
		if channel != "stable" and not flag:
			print("::warning::%s is on the %s channel by its version, but its GitHub pre-release flag "
				"is %s. The version wins in the announcement and in the app; fix the flag on the "
				"release so the two agree." % (args.tag, channel, "true" if flag else "false"))
	if len(text) > MAX_CHARS:
		raise SystemExit("::error::the announcement is %d characters; the tracker posts at most %d and "
			"would drop lines from the end." % (len(text), MAX_CHARS))
	if args.check:
		sys.stdout.write(text)
		return 0
	if args.out:
		notes = ""
		if args.notes and os.path.isfile(args.notes):
			with open(args.notes, encoding="utf-8") as f:
				notes = f.read()
		with open(args.out, "w", encoding="utf-8") as f:
			f.write(body(notes, text))
		print("release body written to %s (channel %s)" % (args.out, channel))
		return 0
	sys.stdout.write(text)
	return 0


if __name__ == "__main__":
	sys.exit(main())
