"""The release announcement says which channel a build is on, and the channel comes from the build.

Run with Python 3:  python3 tests/test_announcement.py

The tracker bot is repo-agnostic: it posts whatever is between its markers in the release body and
adds nothing. So the wording, the channel, the link and the "update from inside the app" line all
have to come from this repository, and they have to agree with the channel the app will work out for
that build - otherwise a person is told the wrong thing about which updates they will be offered.

What is checked here: every channel renders its own wording and its own update line; the channel is
the one the app derives from the version, with the GitHub flag only filling in when the version says
nothing; the block is written once, between the bot's markers, and is short enough that the bot will
not drop lines; a release with no changelog entry is refused rather than announced; and the block
names the channel and says the app offers that channel's updates itself.
"""
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))

import announcement  # noqa: E402

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


def checkTrue(label, value):
	check(label, bool(value), True)


def changelogWith(version, date="2026-12-25", bullets=("- **A thing changed.** and here is why it matters.",)):
	handle = tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8")
	handle.write("# Changelog\n\n## [%s] - %s\n\nAn entry.\n\n### Changed\n%s\n" % (version, date, "\n".join(bullets)))
	handle.close()
	return handle.name


cl = changelogWith("0.3.0")
rc_cl = changelogWith("0.3.0-rc.1")
beta_cl = changelogWith("0.3.0-beta.2")
dev_cl = changelogWith("0.3.0-dev.5")
plain_cl = changelogWith("0.2.1+build.10")

# --- the channel comes from the version ---------------------------------------------------------

check("a stable version is announced as stable",
	announcement.render("v0.3.0", "https://x.invalid/1", changelog=cl, date="2026-12-25")[0], "stable")
check("an rc version is announced as rc",
	announcement.render("v0.3.0-rc.1", "https://x.invalid/1", changelog=rc_cl, date="2026-12-25")[0], "rc")
check("a beta version is announced as beta",
	announcement.render("v0.3.0-beta.2", "https://x.invalid/1", changelog=beta_cl, date="2026-12-25")[0], "beta")
check("a dev version is announced as dev",
	announcement.render("v0.3.0-dev.5", "https://x.invalid/1", changelog=dev_cl, date="2026-12-25")[0], "dev")
# He settled on 25 December 2026 that the flag gates receipt rather than naming a channel, and that
# the words must not call a markerless build a release candidate: it is a pre-release of the version
# it carries, on the channel that version names.
check("a flagged release on the stable line is still on the stable channel",
	announcement.render("v0.2.1+build.10", "https://x.invalid/1", prerelease=True, changelog=plain_cl, date="2026-12-25")[0], "stable")
flagged_text = announcement.render("v0.2.1+build.10", "https://x.invalid/1", prerelease=True, changelog=plain_cl, date="2026-12-25")[1]
checkTrue("and it says it is a pre-release of its version", "This is a pre-release of 0.2.1, not a full release." in flagged_text)
checkTrue("and says promotion is what makes it the stable build", "when it is promoted" in flagged_text)
checkTrue("and never calls it a release candidate", "release candidate" not in flagged_text)
checkTrue("nor names an rc channel", "rc channel" not in flagged_text and "release candidate channel" not in flagged_text)
check("the same release unflagged is stable",
	announcement.render("v0.2.1+build.10", "https://x.invalid/1", prerelease=False, changelog=plain_cl, date="2026-12-25")[0], "stable")
check("the version wins when the flag disagrees",
	announcement.render("v0.3.0-dev.5", "https://x.invalid/1", prerelease=False, changelog=dev_cl, date="2026-12-25")[0], "dev")

# --- what a person reads ------------------------------------------------------------------------

stable_text = announcement.render("v0.3.0", "https://x.invalid/stable", changelog=cl, date="2026-12-25")[1]
rc_text = announcement.render("v0.3.0-rc.1", "https://x.invalid/rc", changelog=rc_cl, date="2026-12-25")[1]
dev_text = announcement.render("v0.3.0-dev.5", "https://x.invalid/dev", changelog=dev_cl, date="2026-12-25")[1]

checkTrue("a stable announcement says it is a full release", "This is a full release, not a pre-release." in stable_text)
checkTrue("an rc announcement says it is a pre-release", "a pre-release, not a full release" in rc_text)
checkTrue("a dev announcement says what it is", "This is a dev build" in dev_text)
checkTrue("every announcement names the channel it belongs to", "the stable channel" in stable_text)
checkTrue("and the rc one names its own", "release candidate channel" in rc_text)
checkTrue("and the dev one names its own", "dev channel" in dev_text)
checkTrue("every announcement says the app updates itself", "menu, Check for updates" in stable_text)
checkTrue("the same for an rc", "menu, Check for updates" in rc_text)
checkTrue("the link is the release's own", "https://x.invalid/stable" in stable_text)
checkTrue("what changed is in it", "A thing changed" in stable_text)
checkTrue("the version and the date are in it", "Version 0.3.0, published 25 December 2026" in stable_text)

# The date is the day the release is published, which the publisher gives, and not the changelog
# entry's date: build 3's entry was written on 28 December and the release went out on the 29th, and
# the announcement named the wrong day.
late_text = announcement.render("v0.3.0", "https://x.invalid/stable", changelog=cl, date="2026-12-29")[1]
checkTrue("a release published later says the day it was published", "published 29 December 2026" in late_text)
checkTrue("and not the day its changelog entry was written", "28 December" not in late_text and "25 December" not in late_text)
try:
	announcement.render("v0.3.0", "https://x.invalid/stable", changelog=cl)
	checkTrue("an announcement with no publish date is refused", False)
except SystemExit:
	checkTrue("an announcement with no publish date is refused", True)

# Each channel has its own signing key, so changing channel is an uninstall and a fresh install.
# Saying otherwise in an announcement would send people to a screen that cannot do it.
for name, text in (("stable", stable_text), ("rc", rc_text), ("dev", dev_text)):
	checkTrue("the %s announcement says moving channel is a fresh install" % name, "fresh install" in text)
	checkTrue("and does not suggest the app can switch channel for you", "switch" not in text.lower())

# --- the block the bot reads ---------------------------------------------------------------------

body = announcement.body("Notes for a release.\n", rc_text)
check("the markers appear exactly once each",
	(body.count(announcement.START), body.count(announcement.END)), (1, 1))
check("the block comes after the notes", body.index("Notes for a release.") < body.index(announcement.START), True)
check("the bot reads back exactly what was rendered",
	announcement.announcementOf(body).strip(), rc_text.strip())
check("a body with no block gives the bot nothing to post", announcement.announcementOf("just notes"), None)
checkTrue("a real announcement is well inside the bot's limit",
	len(rc_text) < announcement.MAX_CHARS)

# --- a release that cannot be announced is refused, not guessed at -------------------------------

try:
	announcement.render("v9.9.9", "https://x.invalid/9", changelog=cl, date="2026-12-25")
	check("a version with no changelog entry is refused", False, True)
except SystemExit as e:
	checkTrue("a version with no changelog entry is refused", "no entry for 9.9.9" in str(e))

try:
	announcement.render("v-not-a-version", "https://x.invalid/9", changelog=cl, date="2026-12-25")
	check("something that is not a version is refused", False, True)
except SystemExit as e:
	checkTrue("something that is not a version is refused", "not a version" in str(e))

# --- and the wording really is in the repository, not in the tool --------------------------------

with open(os.path.join(ROOT, "docs", "release-announcement-template.md"), encoding="utf-8") as f:
	template = f.read()
checkTrue("the template is a file in the repository", "{{label}}" in template and "{{changes}}" in template)
checkTrue("it carries the channel line the bot posts", "{{channel_line}}" in template)
checkTrue("and the line about updating inside the app", "{{update_line}}" in template)

print("%d failed" % fails)
sys.exit(1 if fails else 0)
