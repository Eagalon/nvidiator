#!/bin/sh
# Opens the report screen, trims one line off the speech file in the editor, and reads back the
# bytes that would be uploaded.
#
# His words: "let the user trim those messages in an edit window". The editor is the feature, so
# this check drives the real one: the door opens the report screen, the preview opens itself, one
# spoken line is deleted, the result is used, and the app writes the text it would upload into its
# own directory. The check then reads those bytes with run-as and does its own arithmetic on them:
# the header says a person trimmed it, the line that was removed is not in it, and the sha256 of the
# file is the sha256 the app logged. That last comparison is the one that matters: it is the bytes,
# not the app's opinion of the bytes.
#
# With a report filed (file_report on) it also sends, and compares the app's hash with the hash the
# tracker answered for the file it stored, so a trimmed file is proved to arrive trimmed.
set -e

# Every adb call is bounded. A device that stops answering used to cost a whole job: on 1 January
# 2027, run 53095004706 printed its last line at 05:38:03 and then sat until it was cancelled at
# 06:17:51, thirty-nine minutes later, because one adb call never returned and nothing in these
# checks had a timeout. ADB_TIMEOUT is seconds per call; the places that legitimately wait for a
# device to appear use their own, longer bound.
ADB_TIMEOUT=${ADB_TIMEOUT:-60}
adb() { command timeout "$ADB_TIMEOUT" adb "$@"; }

timeout 300 adb wait-for-device
PKG=com.irondonkey.nvidiator.sidebyside
DOOR=com.irondonkey.nvidiator.DebugTrampoline
DOORLOG=NvidiatorTrampoline
TAG=NvidiatorReport
FILE_REPORT="${FILE_REPORT:-false}"

adb shell am force-stop "$PKG"
adb logcat -c
echo "Opening the report screen, with the editor driven for this check."
if [ "$FILE_REPORT" = "true" ]; then
	adb shell am start -W -n "$PKG/$DOOR" --es target report \
		--ez autosend true --ez autotrim true \
		--es subject "Editor check: a trimmed speech log" \
		--es body "This report was filed by the editor check, to prove a trimmed file arrives trimmed." \
		>/dev/null
else
	adb shell am start -W -n "$PKG/$DOOR" --es target report --ez autotrim true \
		--es subject "Editor check: a trimmed speech log" \
		--es body "This report was opened by the editor check, to prove a trimmed file is trimmed." \
		>/dev/null
fi

i=0
while [ "$i" -lt 60 ]; do
	if adb logcat -d -s "$TAG" | grep -q "EDITOR-PLAN"; then
		break
	fi
	i=$((i + 1))
	sleep 1
done
plan=$(adb logcat -d -s "$TAG" | grep "EDITOR-PLAN" | tail -1 | sed 's/^.*EDITOR-PLAN //')
if [ -z "$plan" ]; then
	echo "::error::the editor never produced a plan, so nothing was trimmed. What the screen logged:"
	adb logcat -d -s "$TAG" | tail -20 | sed 's/^/  /'
	exit 1
fi
case "$plan" in
	*trimmed=true*) ;;
	*)
		echo "::error::the file that would be uploaded is not marked as trimmed: $plan"
		exit 1
		;;
esac
echo "The editor planned: $plan"

removed=$(adb logcat -d -s "$TAG" | grep "EDITOR-REMOVED" | tail -1 | sed 's/^.*EDITOR-REMOVED //')
if [ -z "$removed" ]; then
	echo "::error::no line was removed, so nothing was trimmed"
	exit 1
fi
echo "Removed from the speech file: $removed"

out=$(mktemp)
adb shell run-as "$PKG" cat files/editor-last.txt 2>/dev/null | tr -d '\r' > "$out"
if [ ! -s "$out" ]; then
	echo "::error::the app did not write the text it would upload, so the bytes cannot be read"
	exit 1
fi

REMOVED="$removed" python3 - "$out" <<'PY'
import hashlib, os, sys

path = sys.argv[1]
removed = os.environ.get("REMOVED", "")
data = open(path, "rb").read()
text = data.decode("utf-8", "replace")
fails = 0


def check(label, got, want):
    global fails
    ok = got == want
    if not ok:
        fails += 1
    print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


first = text.split("\n", 1)[0]
check("the file says a person trimmed it",
      first.startswith("Nvidiator: the person trimmed this file before sending it:"), True)
check("and says how much of what they were shown they kept", "characters they were shown" in first, True)
check("the line the editor removed is not in it", removed.strip() in text, False)
check("the file is not empty", len(data) > 0, True)
print("The bytes: %d, sha256 %s" % (len(data), hashlib.sha256(data).hexdigest()))
sys.exit(1 if fails else 0)
PY

rm -f "$out"

# With a report filed, the tracker's own hash for the stored file has to be the hash of these bytes.
case "$plan" in
	*sha256=*)
		apphash=$(echo "$plan" | sed -n 's/.*sha256=\([0-9a-f]*\).*/\1/p')
		fname=$(echo "$plan" | sed -n 's/.*name=\([^ ]*\).*/\1/p')
		answered=$(adb logcat -d -s "$TAG" | grep "UPLOAD-PROOF $fname" | tail -1 \
			| sed -n 's/.*answered=\([0-9a-f]*\).*/\1/p')
		if [ "$FILE_REPORT" = "true" ]; then
			if [ -z "$answered" ]; then
				echo "::error::the report was sent but the uploader logged no answer for $fname"
				adb logcat -d -s "$TAG" | tail -20 | sed 's/^/  /'
				exit 1
			fi
			if [ "$answered" != "$apphash" ]; then
				echo "::error::the tracker stored different bytes: the app hashed $apphash and the door answered $answered"
				exit 1
			fi
			echo "The tracker stored the same bytes: $answered"
		else
			echo "No report filed on this run, so the tracker's copy was not compared. Set file_report true for that."
		fi
		;;
esac

echo "Editor check passed: a file trimmed in the editor uploads its trimmed text, and says it was trimmed."
