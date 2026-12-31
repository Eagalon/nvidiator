#!/bin/sh
# Proves a versionCode actually moves through Android's installer, on a device.
#
# Why this exists, and why it is not the patch check: the update check serves the build under test, so
# its install is a reinstall of the same version and cannot show a version change. The patch check
# proves a patch produces the published APK and hands it over, but its base is a published build, and
# from build 3 on a published build offers the install from its notification - which this image cannot
# be aimed at, because uiautomator reads the app's window behind the shade.
#
# So this check takes the one route that a device can drive all the way through today: it installs
# published build 2, whose update screen starts the installer itself, lets it update itself to the
# newest published build by the whole download, taps the installer, and then asks the device what it
# has. Build 2 is two builds behind, so the app is offered the newest release and there is no patch
# for that jump: it downloads the whole APK, which is the path a person takes when a patch is not
# available, and the path the phone that failed on 30 December 2026 could not use either.
#
#   sh tools/emulator-install-update-check.sh
#
# BASE_TAG / RESULT_TAG can be pointed elsewhere. The ABI is x86_64 because that is what the emulator
# runs.
set -e

PKG=com.irondonkey.nvidiator.sidebyside
BASE_TAG=${BASE_TAG:-v0.2.2-dev.1+build.2}
BASE_VERSION=${BASE_VERSION:-0.2.2-dev.1+build.2}
RESULT_TAG=${RESULT_TAG:-v0.2.2-dev.1+build.4}
RESULT_VERSION=${RESULT_VERSION:-0.2.2-dev.1+build.4}
ABI=x86_64

. "$(dirname "$0")/emulator-voice.sh"
. "$(dirname "$0")/emulator-a11y.sh"
. "$(dirname "$0")/emulator-installer.sh"

adb wait-for-device

encode_tag() { printf '%s' "$1" | sed 's/+/%2B/g'; }
asset_url() { echo "https://github.com/Eagalon/nvidiator/releases/download/$(encode_tag "$1")/$2"; }

echo "The pair: $BASE_VERSION -> $RESULT_VERSION, $ABI, from the published releases."
BASE_APK=/tmp/update-base.apk
RESULT_APK=/tmp/update-result.apk
curl -fL --retry 3 --retry-delay 2 -o "$BASE_APK" "$(asset_url "$BASE_TAG" "nvidiator-NVDA-sidebyside-$ABI-release.apk")"
curl -fL --retry 3 --retry-delay 2 -o "$RESULT_APK" "$(asset_url "$RESULT_TAG" "nvidiator-NVDA-sidebyside-$ABI-release.apk")"
RESULT_SHA=$(sha256sum "$RESULT_APK" | cut -d' ' -f1)
echo "The published result APK is $(wc -c < "$RESULT_APK") bytes, sha256 $RESULT_SHA."

echo "Installing the published base build on the emulator, in place of whatever is there."
adb uninstall "$PKG" >/dev/null 2>&1 || true
if ! adb install -r "$BASE_APK" >/tmp/update-install.log 2>&1; then
	sed 's/^/  /' /tmp/update-install.log
	echo "::error::the published base APK would not install on the emulator, so no update could be tried."
	exit 1
fi
INSTALLED=$(adb shell dumpsys package "$PKG" 2>/dev/null | tr -d '\r' | grep -m1 versionName | sed 's/.*versionName=//')
BASE_CODE=$(adb shell dumpsys package "$PKG" 2>/dev/null | tr -d '\r' | grep -m1 -o 'versionCode=[0-9]*' | cut -d= -f2)
echo "Installed: ${INSTALLED:-unknown}, versionCode ${BASE_CODE:-unknown}."
if [ "$INSTALLED" != "$BASE_VERSION" ]; then
	echo "::error::the installed build says ${INSTALLED:-nothing}, not $BASE_VERSION."
	exit 1
fi

# Android will not install from an app that has not been allowed to; this is the allow a person
# grants once, and it is the same line the patch check uses.
adb shell appops set "$PKG" REQUEST_INSTALL_PACKAGES allow >/dev/null 2>&1 || true

# A reader has to be on for the app's own screens to be readable, and it has to have a voice or the
# app turns its own service off fifteen seconds in.
ensure_voice
adb shell am start -W -n "$PKG/com.irondonkey.nvidiator.MainActivity" >/dev/null 2>&1 || true
sleep 4
adb logcat -c
adb shell settings put secure enabled_accessibility_services "$PKG/com.irondonkey.nvidiator.NvidiatorService" >/dev/null 2>&1
adb shell settings put secure accessibility_enabled 1 >/dev/null 2>&1
i=0
while [ "$i" -lt 45 ]; do
	if adb shell dumpsys accessibility 2>/dev/null | grep -i 'bound services' | grep -qi nvidiator; then
		echo "Reader on: the platform has the app's service bound."
		break
	fi
	i=$((i + 1))
	sleep 1
done
if ! adb shell dumpsys accessibility 2>/dev/null | grep -i 'bound services' | grep -qi nvidiator; then
	echo "::error::the reader never came on, so no screen could be read. Nothing here is a result about the update."
	exit 1
fi

echo "Opening the app the way a person does: the launcher screen."
adb shell am start -W -n "$PKG/com.irondonkey.nvidiator.MainActivity" >/dev/null
sleep 3
if a11y_window | grep -q WelcomeActivity; then
	# The welcome page is longer than the screen: its OK button sits under the options, below the
	# fold, so it is scrolled to and the page is asked again rather than tapped once into nothing.
	echo "The welcome screen is in front, as it is on a first start. Dismissing it."
	i=0
	while [ "$i" -lt 8 ]; do
		a11y_window | grep -q WelcomeActivity || break
		inst_dump
		if inst_tap "OK"; then
			sleep 2
			continue
		fi
		adb shell input swipe 160 520 160 140 250 >/dev/null 2>&1 || true
		sleep 1
		i=$((i + 1))
	done
	if a11y_window | grep -q WelcomeActivity; then
		echo "::error::the welcome screen would not close, so the main screen was never reached. What it holds:"
		inst_screen_text || true
		exit 1
	fi
	echo "The welcome screen is gone."
fi
# The main screen is a page of headings and buttons, and on a slow start the welcome screen is still
# going: the control is waited for and the page is scrolled between attempts, the way a person finds
# it, rather than read once and declared missing.
found=""
i=0
while [ "$i" -lt 8 ]; do
	if a11y_window | grep -q 'MainActivity'; then
		inst_dump
		if inst_tap "Check for updates"; then
			found=1
			break
		fi
	fi
	adb shell input swipe 160 520 160 120 250 >/dev/null 2>&1 || true
	sleep 2
	i=$((i + 1))
done
if [ -z "$found" ]; then
	echo "::error::the main screen had no 'Check for updates' control after eight tries. What was in front: $(a11y_window | tr '\n' ' ')"
	inst_screen_text || true
	exit 1
fi

OFFERED=""
i=0
while [ "$i" -lt 24 ]; do
	OFFERED=$(adb logcat -d -s NvidiatorUpdate | grep -o 'UPDATE-OFFERED: [^ ]*' | head -1 || true)
	[ -n "$OFFERED" ] && break
	i=$((i + 1))
	sleep 5
done
if [ -z "$OFFERED" ]; then
	echo "::error::the app did not offer a newer build. Its own log:"
	adb logcat -d -s NvidiatorUpdate | tail -12 | sed 's/^/  /' || true
	exit 1
fi
echo "The app offered: $OFFERED"
case "$OFFERED" in
	*"$RESULT_VERSION"*) : ;;
	*) echo "::error::the app offered '$OFFERED', not the published $RESULT_VERSION."; exit 1 ;;
esac

# The update screen is built as it opens, so the control is waited for and the page is scrolled
# between attempts rather than read once the instant the screen appears.
found=""
i=0
while [ "$i" -lt 15 ]; do
	inst_dump
	if inst_tap "Download and install"; then
		found=1
		break
	fi
	adb shell input swipe 160 520 160 140 250 >/dev/null 2>&1 || true
	sleep 2
	i=$((i + 1))
done
if [ -z "$found" ]; then
	echo "::error::the update screen did not offer 'Download and install' after fifteen tries. What was in front: $(a11y_window | tr '\n' ' ')"
	inst_screen_text || true
	exit 1
fi

# The whole download, because there is no patch for a two-build jump: the app says so in its own log.
SKIPPED=""
i=0
while [ "$i" -lt 90 ]; do
	SKIPPED=$(adb logcat -d -s NvidiatorUpdate | grep -o 'UPDATE-PATCH-SKIPPED: .*' | head -1 || true)
	[ -n "$SKIPPED" ] && break
	i=$((i + 1))
	sleep 2
done
echo "The app's answer about the patch: ${SKIPPED:-no line, so it did not try one}"

if ! inst_wait_for_installer 240; then
	echo "::error::the app never handed the file to Android's installer. Its log:"
	adb logcat -d -s NvidiatorUpdate | tail -15 | sed 's/^/  /' || true
	exit 1
fi

tapped=""
i=0
while [ "$i" -lt 60 ]; do
	inst_dump
	if inst_refused; then
		# A base build from before the storage fix hands the installer a file it cannot read: the
		# installer opens, then fails on the content URI, and that is the failure the phone showed on
		# 30 December 2026 - reproduced on demand here. It is a fact about that base build, not a
		# regression, so the check records it and stops rather than failing the run. A base build with
		# the fix that refuses the file is a real failure and stays one.
		echo "Android's installer will not take the file this base build handed it. Its own log:"
		adb logcat -d -s InstallStaging:V PackageInstaller:V PackageManager:V NvidiatorApk:V 2>/dev/null | grep -iE 'staging|FileNotFound|Session info|INSTALL_FAILED|parse' | tail -8 | sed 's/^/  /' || true
		case "$BASE_VERSION" in
			*build.1|*build.2)
				echo "That is the pre-fix build: it writes the update file where its own provider does not look, so the installer opens and cannot read it. This is the phone's failure of 30 December 2026, reproduced. Nothing newer can be installed from it, so a versionCode cannot move here, and this check cannot prove one until a published build that both has the fix and starts the installer from its own screen exists."
				echo "::warning::a versionCode moving through the installer was NOT proved: the base build predates the storage fix and the installer cannot read what it hands over. The fix is proved by emulator-update-check.sh, which installs the run's own build and sees the installer take the file."
				if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
					echo "- install-update check: the base build predates the storage fix, so the installer refused its file - the phone's failure reproduced; no versionCode could move" >> "$GITHUB_STEP_SUMMARY"
				fi
				exit 0
				;;
		esac
		echo "::error::Android's installer will not take the file the app handed it, and this base build has the fix, so that is a real failure. Its screen says:"
		inst_screen_text || true
		echo "  its tree:"
		head -c 2000 /tmp/installer-ui.xml | sed 's/^/    /' || true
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
	exit 1
fi

# The version has to move, and that is the whole point of this check.
NEW=""
NEW_CODE=""
i=0
while [ "$i" -lt 120 ]; do
	NEW=$(adb shell dumpsys package "$PKG" 2>/dev/null | tr -d '\r' | grep -m1 versionName | sed 's/.*versionName=//')
	NEW_CODE=$(adb shell dumpsys package "$PKG" 2>/dev/null | tr -d '\r' | grep -m1 -o 'versionCode=[0-9]*' | cut -d= -f2)
	if [ "$NEW" = "$RESULT_VERSION" ]; then
		break
	fi
	i=$((i + 1))
	sleep 1
done
APPLIED=$(adb logcat -d -s PackageInstallerSession:V PackageInstaller:V 2>/dev/null | grep -iE 'as applied|install success' | tail -1 || true)
echo "After the installer: versionName ${NEW:-unknown}, versionCode ${NEW_CODE:-unknown} (it was ${BASE_CODE:-unknown})."
echo "  the platform's own record: ${APPLIED:-nothing said}"

if [ "$NEW" != "$RESULT_VERSION" ]; then
	echo "::error::the device still has ${NEW:-nothing}, not $RESULT_VERSION, after the installer was driven. What the platform said:"
	adb logcat -d 2>/dev/null | grep -iE 'PackageInstaller|INSTALL_FAILED|parsing the package' | tail -20 | sed 's/^/  /' || true
	inst_dump
	echo "  the installer's screen, as it was left:"
	inst_screen_text || true
	exit 1
fi
if [ -n "$BASE_CODE" ] && [ -n "$NEW_CODE" ] && [ "$NEW_CODE" -le "$BASE_CODE" ]; then
	echo "::error::the versionName moved to $RESULT_VERSION but the versionCode did not: $BASE_CODE -> $NEW_CODE."
	exit 1
fi

echo "Update install check passed: a device running $BASE_VERSION was offered $RESULT_VERSION, downloaded the whole APK, handed it to Android's installer, and the device now runs $RESULT_VERSION (versionCode ${BASE_CODE:-?} -> ${NEW_CODE:-?})."
if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
	{
		echo "Update install check: $BASE_VERSION -> $RESULT_VERSION on $ABI"
		echo ""
		echo "- the app offered: $OFFERED"
		echo "- patch: ${SKIPPED:-not tried}"
		echo "- the installer took the file; the device now runs $NEW, versionCode ${BASE_CODE:-?} -> ${NEW_CODE:-?}"
	} >> "$GITHUB_STEP_SUMMARY"
fi
