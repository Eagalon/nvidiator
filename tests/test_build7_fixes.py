"""The three fixes in build 7 that are not about packaging, each held by the shape it has to keep.

Run with Python 3:  python3 tests/test_build7_fixes.py

These are checks on code rather than behaviour, which is the honest limit here: the channel a build
carries, the sentence a command says, and which thread a call runs on are all things a phone proves
and a build machine cannot. What they can do is stop the fix being undone by a tidy-up.

1. About and the update screen call a build "stable" from its version string alone, so a dev build
   published as a pre-release says "Update channel: stable". The channel is now put in by the
   release job, from the step that decides it, and Updater reads that before the version.
2. Copy-last-phrase said "There is no text on the clipboard" when nothing had been said yet.
3. The add-on store called into Python for its "suggested" list on the screen thread.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


def read(*parts):
	return open(os.path.join(ROOT, *parts), encoding="utf-8").read()


gradle = read("build.gradle")
workflow = read(".github", "workflows", "android.yml")
updater = read("src", "main", "java", "com", "irondonkey", "nvidiator", "Updater.java")
service = read("src", "main", "java", "com", "irondonkey", "nvidiator", "NvidiatorService.java")
online = read("src", "main", "java", "com", "irondonkey", "nvidiator", "OnlineAddonsActivity.java")
strings = read("src", "main", "res", "values", "strings.xml")

# 1. The channel is baked in, and read before the version.
check("build.gradle declares the published channel",
	bool(re.search(r'buildConfigField\s+"String",\s*"PUBLISHED_CHANNEL"', gradle)), True)
check("and whether it was published as a pre-release",
	bool(re.search(r'buildConfigField\s+"boolean",\s*"PUBLISHED_PRERELEASE"', gradle)), True)
check("the release job passes both to Gradle",
	workflow.count("-PpublishedChannel=${{ steps.channel.outputs.channel }} -PpublishedPrerelease=${{ steps.channel.outputs.prerelease }}"), 3)
check("the channel step in the build job works out the pre-release flag too",
	'echo "prerelease=$PRERELEASE" >> "$GITHUB_OUTPUT"' in workflow, True)
channel_body = updater[updater.find("static String channel()"):]
channel_body = channel_body[:channel_body.find("\n    }")]
check("Updater reads the published channel first",
	channel_body.find("BuildConfig.PUBLISHED_CHANNEL") < channel_body.find("BuildConfig.VERSION_NAME"), True)
check("and still falls back to the version for a build made by hand",
	"BuildConfig.VERSION_NAME" in channel_body, True)

# 2. Copy-last-phrase says the history is empty, not that the clipboard is.
body = service[service.find("private void copyLastPhrase()"):]
body = body[:body.find("\n    }")]
check("copy-last-phrase says nothing has been said yet", "R.string.history_empty" in body, True)
check("and no longer says the clipboard is empty", "clipboardEmpty" in body, False)

# 3. Nothing on the add-on store screen calls into Python from the screen thread.
add_items = online[online.find("private void addItems("):]
add_items = add_items[:add_items.find("\n    private ")]
check("addItems does not call into Python", "callAttr" in add_items, False)
check("the suggested list is fetched with the page, on the worker",
	"store().callAttr(\"suggested\")" in online and online.find("store().callAttr(\"suggested\")") < online.find("runOnUiThread(() -> addItems("), True)

# 4. The note no longer tells the reader the channel comes from the version.
check("the note says the channel was recorded when the build was published",
	"The channel is the one this build was published on" in strings, True)

print("%d failed" % fails)
sys.exit(1 if fails else 0)
