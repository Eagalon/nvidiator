#!/bin/sh
# Proves the update check from inside the installed app, without publishing a release.
#
# The app is started with a feed URL and told to run the check and the download by itself (both
# are debug-build extras; a release build ignores them). The feed is a small HTTP server on the
# machine running the emulator, serving a GitHub-shaped releases list whose one release is
# 0.2.2+build.6 - newer than the installed 0.2.1+build.5, on the same channel - and an APK file
# beside it. Reaching 10.0.2.2 is the emulator's way of reaching its host.
#
# What this proves: the app asks the feed, decides that build is an update for the version it is
# running, offers it, downloads the APK and checks it is a real file. What it does not prove: a
# real GitHub release being installed, because no newer release exists and publishing one is the
# owner's decision, not a test's.
set -e

# Every adb call is bounded. A device that stops answering used to cost a whole job: on 1 January
# 2027, run 53095004706 printed its last line at 05:38:03 and then sat until it was cancelled at
# 06:17:51, thirty-nine minutes later, because one adb call never returned and nothing in these
# checks had a timeout. ADB_TIMEOUT is seconds per call; the places that legitimately wait for a
# device to appear use their own, longer bound.
ADB_TIMEOUT=${ADB_TIMEOUT:-60}
adb() { command timeout "$ADB_TIMEOUT" adb "$@"; }

# The build offered by the feed has to be newer than the one installed, and the installed version
# changes with every release, so it is worked out from build.gradle rather than hard-coded: the
# next patch, on the stable path, which every channel can see.
INSTALLED=$(grep -oP 'versionName\s*=\s*"\K[^"]+' build.gradle)
NEXT=$(python3 - "$INSTALLED" <<'PY'
import re, sys
m = re.match(r"^(\d+)\.(\d+)\.(\d+)", sys.argv[1])
print("%s.%s.%d" % (m.group(1), m.group(2), int(m.group(3)) + 1))
PY
)
echo "Installed $INSTALLED; the feed will offer $NEXT."

PORT=8099
FEED_DIR=$(mktemp -d)
# The APK served as the "update" has to be the variant the emulator installed, because the app
# checks the signature of what it downloads: a release-signed APK offered to a debug install is
# refused with "the APK is signed for another channel", which is the app behaving correctly and the
# harness failing. That is exactly what happened when this line took the first of two x86_64 files
# in the artifact, so the name is pinned, there is no fallback, and the log always says which file
# was served. A silent fallback is how a harness reports a fact it did not measure.
APK_COUNT=$(find apks -type f -name '*x86_64*debug*.apk' | wc -l)
if [ "$APK_COUNT" -ne 1 ]; then
	echo "::error::expected exactly one x86_64 debug APK in apks/ to serve as the update, found $APK_COUNT. What is there:"
	find apks -type f -name '*.apk' | sort | sed 's/^/  /'
	exit 1
fi
APK=$(find apks -type f -name '*x86_64*debug*.apk')
cp "$APK" "$FEED_DIR/update.apk"
SIZE=$(wc -c < "$FEED_DIR/update.apk")
cat > "$FEED_DIR/releases" <<JSON
[
  {
    "tag_name": "v$NEXT",
    "name": "Nvidiator $NEXT",
    "draft": false,
    "prerelease": false,
    "body": "A build that exists only so the update check can be exercised.",
    "published_at": "2026-12-24T00:00:00Z",
    "assets": [
      {
        "name": "nvidiator-sidebyside-x86_64-debug.apk",
        "browser_download_url": "http://10.0.2.2:$PORT/update.apk",
        "size": $SIZE
      }
    ]
  }
]
JSON

python3 -m http.server "$PORT" --directory "$FEED_DIR" >/tmp/feed.log 2>&1 &
FEED_PID=$!
trap 'kill $FEED_PID 2>/dev/null || true' EXIT
sleep 2
echo "Feed serving $FEED_DIR on port $PORT, update APK is $SIZE bytes, copied from $APK."

# Closed, then running with its Python core up: the check before this one leaves a screen open that
# swallows the next intent, and a cold app has not started Python, which both of the screens below
# depend on. tools/emulator-warm-up.sh explains both failures.
#
# Not --best-effort here, unlike the About check: the update client is Python, so without the core
# this check cannot look at anything. Carrying on without one does not make the check cheaper, it
# makes it fail later and about the wrong thing - which is what happened on 51747961575, where the
# run reported "the app did not offer the newer build from the feed" three minutes after the core
# had in fact never started.
sh tools/emulator-warm-up.sh

adb logcat -c
# Through the debug trampoline: UpdateActivity is unexported on purpose.
adb shell am start -W -n \
	com.irondonkey.nvidiator.sidebyside/com.irondonkey.nvidiator.DebugTrampoline \
	--es target update \
	--es feed "http://10.0.2.2:$PORT/releases" \
	--ez autoupdate true

OFFERED=""
DOWNLOADED=""
i=0
while [ "$i" -lt 36 ]; do
	OFFERED=$(adb logcat -d -s NvidiatorUpdate | grep -o 'UPDATE-OFFERED: [^ ]*' | head -1 || true)
	DOWNLOADED=$(adb logcat -d -s NvidiatorUpdate | grep -o 'UPDATE-DOWNLOAD: bytes=[0-9]*' | head -1 || true)
	if [ -n "$OFFERED" ] && [ -n "$DOWNLOADED" ]; then
		break
	fi
	i=$((i + 1))
	sleep 5
done

if [ -z "$OFFERED" ]; then
	adb logcat -d -s NvidiatorUpdate || true
	echo "::error::the app did not offer the newer build from the feed"
	exit 1
fi
echo "Offered: $OFFERED"
if [ -z "$DOWNLOADED" ]; then
	adb logcat -d -s NvidiatorUpdate || true
	echo "::error::the app offered the update but did not download it"
	exit 1
fi
echo "Downloaded: $DOWNLOADED (the served APK is $SIZE bytes)"
if [ -n "$GITHUB_STEP_SUMMARY" ]; then
	echo "Update check: offered $OFFERED and $DOWNLOADED from a feed serving a 0.2.2 build" >> "$GITHUB_STEP_SUMMARY"
fi
