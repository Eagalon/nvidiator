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

. "$(dirname "$0")/emulator-a11y.sh"
. "$(dirname "$0")/emulator-installer.sh"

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

PKG=com.irondonkey.nvidiator.sidebyside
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

# --- through the installer ------------------------------------------------------------------------
#
# The part that was never proved, and the part a real phone failed on: the app hands the file it
# downloaded to Android's installer, and the installer either takes it or says it cannot parse it.
# The run above stopped at "downloaded" on purpose, which is exactly how a broken handoff stayed
# invisible for two releases.
#
# This part runs with autoupdate off, so it takes the production route: the download goes to the
# foreground service and the install comes from that service's notification, which is what a person
# taps. The feed serves this same build, so the installer replaces the app with itself: what is being
# proved is the handoff, not a version change - a version change needs two published builds, and that
# is what the patch check does.
echo "=== through the installer: the app's own handoff, which no check had driven ==="
adb shell appops set "$PKG" REQUEST_INSTALL_PACKAGES allow >/dev/null 2>&1 || true
CODE_BEFORE=$(adb shell dumpsys package "$PKG" 2>/dev/null | tr -d '\r' | grep -m1 -o 'versionCode=[0-9]*' | cut -d= -f2)
echo "The installed versionCode before the handoff: ${CODE_BEFORE:-unknown}."

adb logcat -c
adb shell am start -W -n \
	"$PKG/com.irondonkey.nvidiator.DebugTrampoline" \
	--es target update \
	--es feed "http://10.0.2.2:$PORT/releases" \
	--ez autoupdate false >/dev/null
sleep 4
echo "What is in front: $(a11y_window | tr '\n' ' ')"

# The screen offers the update; the button is the same one the run above pressed with autoupdate on.
inst_dump
if ! inst_tap "Download and install"; then
	echo "::error::the update screen did not offer the button this time, so the handoff could not be driven. Its screen:"
	inst_screen_text
	exit 1
fi

# The service downloads it and puts the install on its notification, which is the production route.
DOWNLOADED2=""
i=0
while [ "$i" -lt 60 ]; do
	DOWNLOADED2=$(adb logcat -d -s NvidiatorUpdate | grep -o 'UPDATE-DOWNLOAD: bytes=[0-9]*' | head -1 || true)
	[ -n "$DOWNLOADED2" ] && break
	i=$((i + 1))
	sleep 3
done
if [ -z "$DOWNLOADED2" ]; then
	echo "::error::the background download never finished, so there was nothing to hand over. Its log:"
	adb logcat -d -s NvidiatorUpdate | tail -12 | sed 's/^/  /'
	exit 1
fi
echo "The service downloaded it: $DOWNLOADED2"

if ! inst_shade_tap "Download and install" "Install"; then
	echo "::error::the notification carried no install action, so a person would have no way to finish the update."
	exit 1
fi

if ! inst_wait_for_installer 90; then
	echo "  the app's log:"
	adb logcat -d -s NvidiatorUpdate | tail -10 | sed 's/^/    /'
	exit 1
fi

# The installer stages the file before it offers its button, so the button is waited for, and a
# screen that says the file will not parse is caught the moment it appears.
tapped=""
i=0
while [ "$i" -lt 40 ]; do
	inst_dump
	if inst_refused; then
		echo "::error::Android's installer will not take the file the app handed it. Its screen says:"
		inst_screen_text || true
		echo "  its tree:"
		head -c 2000 /tmp/installer-ui.xml | sed 's/^/    /' || true
		echo "  the platform's log, by tag:"
		adb logcat -d -s InstallStaging:V PackageInstaller:V PackageManager:V NvidiatorApk:V 2>/dev/null | tail -25 | sed 's/^/    /' || true
		exit 1
	fi
	if inst_tap "Update" "Install" "Reinstall"; then
		tapped=1
		break
	fi
	i=$((i + 1))
	sleep 2
done
if [ -z "$tapped" ]; then
	echo "::error::the installer never offered a button to finish the install. Its screen:"
	inst_screen_text || true
	adb logcat -d -s InstallStaging:V PackageInstaller:V 2>/dev/null | tail -15 | sed 's/^/  /' || true
	exit 1
fi

# Done means the installer has finished with it: no installer window in front, and the app still
# installed at the version it had. The version does not change here, on purpose - this is the same
# build replacing itself - so the proof is that the installer took the file at all.
i=0
finished=""
while [ "$i" -lt 90 ]; do
	if ! a11y_window | grep -qi 'packageinstaller\|PackageInstaller'; then
		finished=1
		break
	fi
	i=$((i + 1))
	sleep 1
done
CODE_AFTER=$(adb shell dumpsys package "$PKG" 2>/dev/null | tr -d '\r' | grep -m1 -o 'versionCode=[0-9]*' | cut -d= -f2)
echo "After the installer: the app is at versionCode ${CODE_AFTER:-missing} (it was ${CODE_BEFORE:-unknown}), installer window gone: ${finished:-no}."
echo "  what the platform logged, by tag:"
adb logcat -d -s PackageInstaller:V PackageInstallerSession:V NvidiatorApk:V 2>/dev/null | tail -12 | sed 's/^/    /' || true

if [ -z "$finished" ]; then
	echo "::error::the installer was still on screen ninety seconds after the button was pressed."
	exit 1
fi
if [ "$CODE_AFTER" != "$CODE_BEFORE" ]; then
	echo "::error::the app came back at versionCode ${CODE_AFTER:-nothing} and went in as ${CODE_BEFORE:-nothing}; this check serves the same build, so something else was installed."
	exit 1
fi

echo "Update check passed: the app was offered a newer build from a feed, downloaded it, handed it to Android's installer through its own notification, and the installer took it - the app is still installed at versionCode ${CODE_AFTER}."
if [ -n "$GITHUB_STEP_SUMMARY" ]; then
	echo "Update check: offered $OFFERED and $DOWNLOADED from a feed serving a 0.2.2 build" >> "$GITHUB_STEP_SUMMARY"
	echo "- through the installer: the file was taken and the app is still at versionCode $CODE_AFTER" >> "$GITHUB_STEP_SUMMARY"
fi
