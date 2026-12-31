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

# The bypass this check uses to reach the installer is a debug-build thing. The source test says so;
# this says it about the artifact, which is what would ship. A release APK carrying the marker would
# let an intent lift a guard that exists so a test cannot replace the build under test.
# Not `*release*`: the debug artifacts are named "...-debug-DEBUG-SIGNED-not-a-release.apk", so a
# pattern that only looks for the word "release" picks one of those and reports the bypass in a debug
# build - which is where it belongs. The release file is the one that ends in "-release.apk" and has
# no "debug" in its name.
REL_APK=$(find apks -type f -name '*release.apk' ! -name '*debug*' 2>/dev/null | head -1)
if [ -n "$REL_APK" ]; then
	if unzip -p "$REL_APK" 'classes*.dex' 2>/dev/null | grep -qa 'handofftest'; then
		echo "::error::the debug-only test bypass is in the release APK: $REL_APK. A guard that an intent can lift must not exist in a release build."
		exit 1
	fi
	echo "The release APK carries no test bypass: $(basename "$REL_APK") was searched for it and does not have it."
else
	echo "::warning::there is no release APK in apks/ to search for the test bypass, so that check could not run."
fi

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
# One route is driven: the update screen, which is what a test run uses and which reaches the same
# ApkHandoff the release uses. The notification route - the download in the foreground service and
# the install as an action on its notification - is the route a person takes, and it is NOT driven
# here: the shade opens on this image but uiautomator reads the app behind it, so the tap cannot be
# aimed. That leaves the PendingIntent wrapper unproved on a device, which is said here rather than
# left to be discovered.
# The feed serves this same build, so the installer replaces the app with itself: what is proved is
# the handoff, not a version change. A version change needs two published builds, and that is the
# patch check's job.
PKG=com.irondonkey.nvidiator.sidebyside

# Drives the installer once it is in front. Fails with the installer's own screen and the platform's
# log if it will not take the file, or if it never finishes.
drive_installer() {   # $1 = the route, for the record
	if ! inst_wait_for_installer 90; then
		echo "  the app's log:"
		adb logcat -d -s NvidiatorUpdate | tail -10 | sed 's/^/    /'
		exit 1
	fi
	# The installer stages the file before it offers its button, so the button is waited for, and a
	# screen that says the file will not parse is caught the moment it appears.
	tapped=""
	inst_i=0
	while [ "$inst_i" -lt 40 ]; do
		inst_dump
		if inst_refused; then
			echo "::error::Android's installer will not take the file the app handed it ($1). Its screen says:"
			inst_screen_text || true
			echo "  its tree:"
			head -c 2000 /tmp/installer-ui.xml | sed 's/^/    /' || true
			echo "  the platform's log, by tag:"
			adb logcat -d -s InstallStaging:V PackageInstaller:V PackageManager:V NvidiatorApk:V 2>/dev/null | tail -25 | sed 's/^/    /' || true
			# Where the app keeps the file, and whether the disk is the reason it is gone: the update
			# file used to live in the app's cache, which the system trims when storage is tight, and
			# that is the difference between a bad APK and a deleted one.
			echo "  the app's own directories and the free space:"
			adb root >/dev/null 2>&1 || true
			adb wait-for-device
			adb shell "df -h /data 2>/dev/null | tail -1" | sed 's/^/    /' || true
			# Both storage areas: the app has a device-protected one for direct boot, and a file
			# written through one context and read through the other is exactly the shape of a
			# provider that cannot find what the app just wrote.
			adb shell "ls -l /data/user/0/$PKG/files/apk /data/user_de/0/$PKG/files/apk 2>&1" | sed 's/^/    /' || true
			exit 1
		fi
		if inst_tap "Update" "Install" "Reinstall"; then
			tapped=1
			break
		fi
		inst_i=$((inst_i + 1))
		sleep 2
	done
	if [ -z "$tapped" ]; then
		echo "::error::the installer never offered a button to finish the install ($1). Its screen:"
		inst_screen_text || true
		adb logcat -d -s InstallStaging:V PackageInstaller:V 2>/dev/null | tail -15 | sed 's/^/  /' || true
		exit 1
	fi
	# Done means the installer has finished with it. Not "the window went away": after a successful
	# install the installer puts up a screen that says so and stays there until it is dismissed, and
	# waiting for the window to close read that success as a failure for a whole run. So the
	# platform's own record of the session counts - it logs "Marking session N as applied" - as does
	# the window going away on its own.
	inst_i=0
	inst_finished=""
	inst_applied=""
	while [ "$inst_i" -lt 90 ]; do
		inst_applied=$(adb logcat -d -s PackageInstallerSession:V PackageInstaller:V 2>/dev/null \
			| grep -iE 'as applied|install success' | tail -1 || true)
		if [ -n "$inst_applied" ]; then
			inst_finished=1
			break
		fi
		if ! a11y_window | grep -qi 'packageinstaller\|PackageInstaller'; then
			inst_finished=1
			break
		fi
		inst_i=$((inst_i + 1))
		sleep 1
	done
	# The success screen is dismissed so the check after this one does not start on top of it.
	if a11y_window | grep -qi 'packageinstaller\|PackageInstaller'; then
		inst_dump
		inst_tap "Done" "Open" "Close" "OK" || true
		adb shell input keyevent KEYCODE_BACK >/dev/null 2>&1 || true
		sleep 2
	fi
	inst_code=$(adb shell dumpsys package "$PKG" 2>/dev/null | tr -d '\r' | grep -m1 -o 'versionCode=[0-9]*' | cut -d= -f2)
	echo "After the installer ($1): the app is at versionCode ${inst_code:-missing} (it went in as ${CODE_BEFORE:-unknown}), finished: ${inst_finished:-no}."
	echo "  the platform's own record: ${inst_applied:-nothing said}"
	echo "  what the platform logged, by tag:"
	adb logcat -d -s PackageInstaller:V PackageInstallerSession:V NvidiatorApk:V 2>/dev/null | tail -10 | sed 's/^/    /' || true
	if [ -z "$inst_finished" ]; then
		echo "::error::the installer was still on screen ninety seconds after the button was pressed ($1)."
		exit 1
	fi
	if [ "$inst_code" != "$CODE_BEFORE" ]; then
		echo "::error::the app came back at versionCode ${inst_code:-nothing} and went in as ${CODE_BEFORE:-nothing}; this check serves the same build, so something else was installed ($1)."
		exit 1
	fi
	echo "The installer took the file and finished ($1)."
}

adb shell appops set "$PKG" REQUEST_INSTALL_PACKAGES allow >/dev/null 2>&1 || true
CODE_BEFORE=$(adb shell dumpsys package "$PKG" 2>/dev/null | tr -d '\r' | grep -m1 -o 'versionCode=[0-9]*' | cut -d= -f2)
echo "The installed versionCode before the handoff: ${CODE_BEFORE:-unknown}."

# --- the route a check can actually drive here ------------------------------------------------------
#
# The notification route is not driven here, and that is a gap stated rather than hidden. The shade
# opens on this image, but uiautomator reads the app's window behind it, so a tap aimed at the
# notification's action lands on whatever is underneath - twice it landed on the app's own Download
# button, and the run then reported the app for the instrument's fault. The helper for the shade
# stays in tools/emulator-installer.sh for a device or an image where it can be aimed.
#
# What that leaves unproved is the PendingIntent wrapper in UpdateDownloadService: the same intent,
# built by the same ApkHandoff, wrapped for a notification. The screen route below proves the intent;
# the wrapper is the one part of the handoff with no device proof, and the check says so in its own
# header.
echo "=== through the installer: the update screen hands it over ==="
# Force-stopped first: the run above left the update screen open, and a warm start of an activity
# that is already there delivers no new intent to its onCreate, so it would neither check nor
# download again - which read as "the screen's download never finished" when nothing had been asked
# for. A cold start is what a person's next visit is.
adb shell am force-stop "$PKG" >/dev/null 2>&1 || true
sleep 2
# A cold app has not started its Python core, and the update client is Python: without this the
# check waits for an offer the app cannot make yet. tools/emulator-warm-up.sh is the same warm-up
# the check before this one used, and it explains both failures it exists for.
sh tools/emulator-warm-up.sh
adb logcat -c
adb shell am start -W -n \
	"$PKG/com.irondonkey.nvidiator.DebugTrampoline" \
	--es target update \
	--es feed "http://10.0.2.2:$PORT/releases" \
	--ez autoupdate true --ez handofftest true >/dev/null
DOWNLOADED3=""
inst_i=0
while [ "$inst_i" -lt 60 ]; do
	# Any of the app's own "the file is ready" lines will do: a patch that was used, a download that
	# finished, or the ready line after either.
	DOWNLOADED3=$(adb logcat -d -s NvidiatorUpdate \
		| grep -oE 'UPDATE-(DOWNLOAD: bytes=[0-9]*|PATCHED: bytes=[0-9]*|READY)' | head -1 || true)
	[ -n "$DOWNLOADED3" ] && break
	inst_i=$((inst_i + 1))
	sleep 3
done
if [ -z "$DOWNLOADED3" ]; then
	echo "::error::the screen's own download never finished. Its log:"
	adb logcat -d -s NvidiatorUpdate | tail -12 | sed 's/^/  /' || true
	echo "  and what the app said around it, whatever the tag:"
	adb logcat -d 2>/dev/null | grep -iE 'nvidiator|python|core' | tail -15 | sed 's/^/    /' || true
	exit 1
fi
echo "The screen downloaded it: $DOWNLOADED3"
drive_installer "the screen"

echo "Update check passed: the app was offered a newer build from a feed, downloaded it, and handed it to Android's installer through the app's own handoff, which the installer took - the app is still installed at versionCode ${CODE_BEFORE}."
if [ -n "$GITHUB_STEP_SUMMARY" ]; then
	echo "Update check: offered $OFFERED and $DOWNLOADED from a feed serving a 0.2.2 build" >> "$GITHUB_STEP_SUMMARY"
	echo "- through the installer: the file was taken and the app is still at versionCode $CODE_BEFORE" >> "$GITHUB_STEP_SUMMARY"
fi
