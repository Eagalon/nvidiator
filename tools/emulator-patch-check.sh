#!/bin/sh
# Proves that a device applies a published patch and ends up with the published APK.
#
# The one step that was never proved on a device: everything else was, the host serving a manifest
# and a patch whose sha256 matches included. It could not be proved while the newest build was the
# one the harness had just installed, because a patch only exists between two published builds.
#
# So this check does not use the build it is running beside. It installs the published
# 0.2.2-dev.1+build.1 x86_64 APK and then drives the app the way a person does, because a published
# build is a release build and carries no debug door: the main screen, "Check for updates", then
# "Download and install". The screen it is driving is read with uiautomator, not with the app's own
# dump, for the same reason - a release build answers no debug dump at all (the receiver lives in
# src/debug), so on 28 December 2026 this check drove a screen it could not read and stopped there.
# The app asks GitHub for the newest release on its channel, finds build 2,
# asks the channel's manifest for a patch from the build it is running, downloads that patch from
# the real host, applies it to its own installed APK, checks the result against the manifest's
# resultSha256 and against its own signing key, and stops: the download service never installs by
# itself, and the installer only opens when a person taps it.
#
# Then it goes one step further, because stopping here is what let a real phone fail on
# 30 December 2026: the app built the file, handed it to Android's installer, and the installer said
# it could not parse the package. The file was the published APK, byte for byte - so the gap was
# between the file and the installer, and nothing in this repository had ever crossed it.
#
# So the last part taps the installer the way a person does and then asks the device what it now has
# installed: the versionName must be the result build's and the versionCode must have moved. That is
# the only evidence that a patched APK installs, and a run that stops before it proves half a update.
#
# What it proves: fetch, apply, verify, and install, on a device, against published bytes.
#
#   sh tools/emulator-patch-check.sh
#
# BASE_TAG / RESULT_TAG and their versions can be pointed at another published pair. The ABI is
# x86_64 because that is what the emulator runs.
set -e

PKG=com.irondonkey.nvidiator.sidebyside
SERVICE=com.irondonkey.nvidiator.NvidiatorService
SELF="$PKG/$SERVICE"
ABI=x86_64

# The pair is the two newest published dev builds, because a build is only offered the newest release
# on its channel: a base that is two builds behind is offered the newest one and there is no patch for
# that jump, so the app correctly falls back to the whole APK. Keep these two lines pointing at the
# newest published pair, and at the pair whose handoff needs proving - build 2 to build 3 is the pair
# a real phone failed on, which is why it is the one here.
BASE_TAG=${BASE_TAG:-v0.2.2-dev.1+build.2}
BASE_VERSION=${BASE_VERSION:-0.2.2-dev.1+build.2}
RESULT_TAG=${RESULT_TAG:-v0.2.2-dev.1+build.3}
RESULT_VERSION=${RESULT_VERSION:-0.2.2-dev.1+build.3}
MANIFEST=${MANIFEST:-https://ttbot.cinovasoft.com/nvidiator-updates/dev/manifest.json}

. "$(dirname "$0")/emulator-voice.sh"
. "$(dirname "$0")/emulator-a11y.sh"

adb wait-for-device

encode_tag() { printf '%s' "$1" | sed 's/+/%2B/g'; }
asset_url() {   # $1 = tag, $2 = file name
	echo "https://github.com/Eagalon/nvidiator/releases/download/$(encode_tag "$1")/$2"
}

echo "The pair: $BASE_VERSION -> $RESULT_VERSION, $ABI, from the published releases."
BASE_APK=/tmp/patch-base.apk
RESULT_APK=/tmp/patch-result.apk
curl -fL --retry 3 --retry-delay 2 -o "$BASE_APK" \
	"$(asset_url "$BASE_TAG" "nvidiator-NVDA-sidebyside-$ABI-release.apk")"
curl -fL --retry 3 --retry-delay 2 -o "$RESULT_APK" \
	"$(asset_url "$RESULT_TAG" "nvidiator-NVDA-sidebyside-$ABI-release.apk")"
BASE_BYTES=$(wc -c < "$BASE_APK")
RESULT_BYTES=$(wc -c < "$RESULT_APK")
RESULT_SHA=$(sha256sum "$RESULT_APK" | cut -d' ' -f1)
echo "The published base APK is $BASE_BYTES bytes."
echo "The published result APK is $RESULT_BYTES bytes, sha256 $RESULT_SHA."

# The manifest has to describe this exact pair, or nothing below means anything: a patch built from
# other bytes produces a file that is not the published one, and the app would refuse it.
curl -fsSL -o /tmp/patch-manifest.json "$MANIFEST"
ENTRY=$(python3 - "$BASE_VERSION" "$RESULT_VERSION" "$ABI" <<'PY'
import json, sys
base, result, abi = sys.argv[1], sys.argv[2], sys.argv[3]
m = json.load(open("/tmp/patch-manifest.json", encoding="utf-8"))
for e in m.get("patches") or []:
	if e.get("base") == base and e.get("result") == result and e.get("abi") == abi:
		print("%s %s %s %s %s" % (e.get("size"), e.get("baseBytes"), e.get("resultSize"),
			e.get("sha256"), e.get("resultSha256")))
		break
PY
)
if [ -z "$ENTRY" ]; then
	echo "::error::the manifest at $MANIFEST has no $ABI patch from $BASE_VERSION to $RESULT_VERSION, so a phone on the base build would be offered no patch at all. Nothing here is a result about the device."
	exit 1
fi
set -- $ENTRY
PATCH_BYTES=$1
MANIFEST_BASE_BYTES=$2
MANIFEST_RESULT_BYTES=$3
PATCH_SHA=$4
MANIFEST_RESULT_SHA=$5
echo "The manifest entry: patch $PATCH_BYTES bytes sha256 $PATCH_SHA, base $MANIFEST_BASE_BYTES bytes, result $MANIFEST_RESULT_BYTES bytes sha256 $MANIFEST_RESULT_SHA."

if [ "$BASE_BYTES" != "$MANIFEST_BASE_BYTES" ]; then
	echo "::error::the published base APK is $BASE_BYTES bytes and the manifest says its patch was built from $MANIFEST_BASE_BYTES. The published pair and the manifest disagree, so a patch would produce the wrong file."
	exit 1
fi
if [ "$RESULT_SHA" != "$MANIFEST_RESULT_SHA" ]; then
	echo "::error::the published result APK hashes to $RESULT_SHA and the manifest says the patch produces $MANIFEST_RESULT_SHA. The published pair and the manifest disagree."
	exit 1
fi
echo "The published pair and the manifest agree: the patch was built from these bytes and produces these bytes."

echo "Installing the published base build on the emulator, in place of whatever is there."
adb uninstall "$PKG" >/dev/null 2>&1 || true
if ! adb install -r "$BASE_APK" >/tmp/patch-install.log 2>&1; then
	sed 's/^/  /' /tmp/patch-install.log
	echo "::error::the published base APK would not install on the emulator, so no patch could be tried."
	exit 1
fi
INSTALLED=$(adb shell dumpsys package "$PKG" 2>/dev/null | tr -d '\r' | grep -m1 versionName | sed 's/.*versionName=//')
echo "Installed versionName: ${INSTALLED:-unknown}"
if [ "$INSTALLED" != "$BASE_VERSION" ]; then
	echo "::error::the installed build says ${INSTALLED:-nothing}, not $BASE_VERSION, so this is not the base the patch was built from."
	exit 1
fi

# A reader has to be on for the app's own screens to be readable: the descriptions the check taps
# by are the ones the platform hands a screen reader. It also has to have a voice, or the app turns
# its service off fifteen seconds in (its own guard, which the shared helper explains).
reader_on() {
	# The app is started once first: on a freshly installed release build the service would not bind
	# until the app had been through its own start, which is what the first run of this check hit
	# after it installed the published build over the one the run had made.
	adb shell am start -W -n "$PKG/com.irondonkey.nvidiator.MainActivity" >/dev/null 2>&1 || true
	sleep 4
	adb logcat -c
	adb shell settings put secure enabled_accessibility_services "$SELF" >/dev/null 2>&1
	adb shell settings put secure accessibility_enabled 1 >/dev/null 2>&1
	i=0
	while [ "$i" -lt 45 ]; do
		if adb logcat -d | grep -q "core: accessibility service connected"; then
			echo "Reader on: the app's accessibility service connected."
			return 0
		fi
		# The published build is a release build, and the line above is one the app only writes in
		# debug. So take the platform's word for it instead: the service it was asked for is bound.
		if adb shell dumpsys accessibility 2>/dev/null | grep -i 'bound services' | grep -qi nvidiator; then
			echo "Reader on: the platform has the app's service bound. This build does not log its own line."
			return 0
		fi
		i=$((i + 1))
		sleep 1
	done
	echo "::error::the reader never came on, so no screen could be read. Nothing here is a result about the app."
	echo "  the service the platform is asked for: $(adb shell settings get secure enabled_accessibility_services 2>/dev/null | tr -d '\r')"
	echo "  what the platform says about it:"
	adb shell dumpsys accessibility 2>/dev/null | grep -iE "nvidiator|bound services|enabled services" | head -8 | sed 's/^/    /'
	echo "  the app's process: $(adb shell pidof "$PKG" 2>/dev/null | tr -d '\r')"
	return 1
}
# The published build is a release build and logs nothing about its speech. What it does do is turn
# its own service off when it has no voice, so a service the platform still has bound twenty seconds
# after it connected is a service with a voice. Either witness will do; a debug build still gets the
# app's own line.
speech_ready() {
	# No debug witness is asked for here: this check only ever installs a published release build,
	# which logs no SPEECH-READY line, and asking for one printed an ::error that read as a fault
	# when it was the check asking the wrong question.
	echo "This build logs no SPEECH-READY line, as a release build does not. Asking the platform instead."
	i=0
	while [ "$i" -lt 20 ]; do
		if ! adb shell dumpsys accessibility 2>/dev/null | grep -i 'bound services' | grep -qi nvidiator; then
			echo "::error::the service went away ${i}s after it connected, so the app either has no voice or was turned off. Nothing here is a result about the patch."
			return 1
		fi
		i=$((i + 1))
		sleep 1
	done
	echo "Speech ready: the platform still has the service bound twenty seconds on, so the app has a voice."
	return 0
}

# Android will not install an update from an app that has not been allowed to, and this build asks
# before it hands the file over. The allow is what a person grants once in Settings; the check grants
# it the same way, so what is tested below is the handoff and not a permission dialog.
adb shell appops set "$PKG" REQUEST_INSTALL_PACKAGES allow >/dev/null 2>&1 || true
BASE_CODE=$(adb shell dumpsys package "$PKG" 2>/dev/null | tr -d '\r' | grep -m1 -o 'versionCode=[0-9]*' | cut -d= -f2)
echo "The installed versionCode before the update: ${BASE_CODE:-unknown}."

ensure_voice
reader_on || exit 1
speech_ready || exit 1

# Taps a labelled control on the screen the check is holding, and says which window that was. The
# same rule as every other check: a tap is only made on a tree that belongs to the window the check
# expects, so a stale tree cannot move the screen somewhere else.
tap_label() {   # $1 = text to find, $2 = activity expected, $3 = rounds to scroll looking for it
	label=$1
	want=$2
	rounds=${3:-2}
	n=0
	while [ "$n" -le "$rounds" ]; do
		if ! a11y_expect /tmp/patch-a11y.txt "$want" 20; then
			echo "::error::could not read the screen the '$label' control is on: the window in front was not $want."
			return 1
		fi
		xy=$(python3 - "$label" <<'PY'
import re, sys
want = sys.argv[1].lower()
for line in open("/tmp/patch-a11y.txt", encoding="utf-8").read().splitlines():
	m = re.search(r'text="([^"]*)"', line)
	d = re.search(r'desc="([^"]*)"', line)
	label = (m.group(1) if m else "") or (d.group(1) if d else "")
	xy = re.search(r"at=(\d+),(\d+)", line)
	if xy and label.strip().lower() == want:
		print("%s %s" % (xy.group(1), xy.group(2)))
		break
PY
)
		if [ -n "$xy" ]; then
			echo "Tapping '$label' at $xy on $want."
			adb shell input tap $xy
			sleep 2
			return 0
		fi
		n=$((n + 1))
		[ "$n" -le "$rounds" ] || break
		echo "'$label' is not on the screen yet; scrolling down (round $n of $rounds)."
		# A long swipe, because the main screen is a page of headings and buttons and a 200px nudge
		# never reached the update button on 28 December 2026.
		adb shell input swipe 160 520 160 120 250
		sleep 1
	done
	echo "::error::no control named '$label' on $want after $rounds scrolls."
	echo "  the labels the last tree held:"
	sed -n 's/.*text="\([^"]*\)" desc="\([^"]*\)".*/  text: \1 | desc: \2/p' /tmp/patch-a11y.txt | grep -vE 'text: \| desc: $' | head -20
	return 1
}

echo "Opening the app the way a person does: the launcher screen."
adb shell am start -W -n "$PKG/com.irondonkey.nvidiator.MainActivity" >/dev/null
sleep 3
# A fresh install opens its welcome screen once, and it sits in front of everything else.
if a11y_window | grep -q WelcomeActivity; then
	echo "The welcome screen is in front, as it is on a first start. Dismissing it."
	a11y_expect /tmp/patch-a11y.txt WelcomeActivity 15 || exit 1
	tap_label "OK" WelcomeActivity 1 || exit 1
	sleep 2
fi
tap_label "Check for updates" MainActivity 8 || exit 1

# The check has to have actually offered build 2, or the download that follows would be about
# something else. UPDATE-OFFERED is the app's own line for that.
i=0
OFFERED=""
while [ "$i" -lt 24 ]; do
	OFFERED=$(adb logcat -d -s NvidiatorUpdate | grep -o 'UPDATE-OFFERED: [^ ]* channel=[a-z]*' | head -1 || true)
	[ -n "$OFFERED" ] && break
	i=$((i + 1))
	sleep 5
done
if [ -z "$OFFERED" ]; then
	echo "::error::the app did not offer a newer build. Its own log:"
	adb logcat -d -s NvidiatorUpdate | tail -15 | sed 's/^/  /'
	exit 1
fi
echo "The app offered: $OFFERED"
case "$OFFERED" in
	*"$RESULT_VERSION"*) : ;;
	*)
		echo "::error::the app offered '$OFFERED', which is not the published $RESULT_VERSION the patch was built for."
		exit 1
		;;
esac

tap_label "Download and install" UpdateActivity 2 || exit 1

PATCHED=""
SKIPPED=""
REJECTED=""
i=0
while [ "$i" -lt 72 ]; do
	PATCHED=$(adb logcat -d -s NvidiatorUpdate | grep -o 'UPDATE-PATCHED: bytes=[0-9]* patchBytes=[0-9]*' | head -1 || true)
	SKIPPED=$(adb logcat -d -s NvidiatorUpdate | grep -o 'UPDATE-PATCH-SKIPPED: .*' | head -1 || true)
	REJECTED=$(adb logcat -d -s NvidiatorUpdate | grep -o 'UPDATE-PATCH-REJECTED: .*' | head -1 || true)
	if [ -n "$PATCHED" ] || [ -n "$SKIPPED" ] || [ -n "$REJECTED" ]; then
		break
	fi
	i=$((i + 1))
	sleep 5
done

echo "The app's own answer, from its log:"
adb logcat -d -s NvidiatorUpdate | grep -E 'UPDATE-(OFFERED|PATCH|DOWNLOAD|READY|CHANNEL)' | tail -12 | sed 's/^/  /'

if [ -n "$SKIPPED" ]; then
	echo "::error::the app did not use a patch: $SKIPPED"
	echo "  The manifest has an entry for this pair, so this is the app or the host, not the check."
	exit 1
fi
if [ -n "$REJECTED" ]; then
	echo "::error::the app used the patch and refused the result: $REJECTED"
	exit 1
fi
if [ -z "$PATCHED" ]; then
	echo "::error::no patch was used within six minutes: the app neither patched nor skipped. What the update screen logged is above."
	exit 1
fi
echo "The app patched itself: $PATCHED"

GOT_BYTES=$(echo "$PATCHED" | sed -n 's/.*bytes=\([0-9]*\).*/\1/p')
GOT_PATCH_BYTES=$(echo "$PATCHED" | sed -n 's/.*patchBytes=\([0-9]*\).*/\1/p')
if [ "$GOT_BYTES" != "$MANIFEST_RESULT_BYTES" ]; then
	echo "::error::the app produced $GOT_BYTES bytes and the published APK is $MANIFEST_RESULT_BYTES."
	exit 1
fi
if [ "$GOT_PATCH_BYTES" != "$PATCH_BYTES" ]; then
	echo "::error::the app downloaded $GOT_PATCH_BYTES patch bytes and the manifest says $PATCH_BYTES."
	exit 1
fi

# The file itself. The app is a release build, so its data directory is not readable as the shell
# user; on this image adb can be root, and that is the only way to hash the file rather than take
# the app's word for it.
adb root >/tmp/patch-root.log 2>&1 || true
adb wait-for-device
sleep 3
adb shell "ls -l /data/data/$PKG/cache/apk/" 2>&1 | sed 's/^/  /' || true
if ! adb shell "cat /data/data/$PKG/cache/apk/update-patched.apk" > /tmp/patched.apk 2>/tmp/patched.err; then
	echo "::error::the patched file could not be read from the device, so it could not be hashed: $(cat /tmp/patched.err)"
	exit 1
fi
PULLED_BYTES=$(wc -c < /tmp/patched.apk)
PULLED_SHA=$(sha256sum /tmp/patched.apk | cut -d' ' -f1)
echo "The file the app produced: $PULLED_BYTES bytes, sha256 $PULLED_SHA."
echo "The published result APK:  $RESULT_BYTES bytes, sha256 $RESULT_SHA."
if [ "$PULLED_SHA" != "$RESULT_SHA" ]; then
	echo "::error::the file the device produced is not the published APK: $PULLED_SHA against $RESULT_SHA."
	exit 1
fi

# --- through the installer ------------------------------------------------------------------------
#
# The file on the device is the published APK, so everything from here is the handoff. A build
# without the background service starts the installer itself as soon as the file is ready, which is
# what the phone that failed on 30 December 2026 was running; a build with the service puts an
# Install action on its notification instead, and a person taps that. Both end on the same screen.

# Reads whatever screen is in front into /tmp/installer-ui.xml. The platform's installer is not our
# app, so it cannot be read with the app's own dump.
installer_dump() {
	adb shell uiautomator dump /sdcard/installer-ui.xml >/dev/null 2>&1 || true
	adb shell cat /sdcard/installer-ui.xml > /tmp/installer-ui.xml 2>/dev/null || true
}

# Taps the first control on the dumped screen whose text or description is one of the given labels,
# preferring the ones named first.
installer_tap_ready() {   # $1.. = labels, in the order to prefer them
	xy=$(python3 - "$@" <<'R7QXPY'
import re, sys
wants = [w.lower() for w in sys.argv[1:]]
try:
	text = open("/tmp/installer-ui.xml", encoding="utf-8", errors="replace").read()
except OSError:
	sys.exit(0)
best = None
for node in re.finditer(r'<node[^>]*>', text):
	tag = node.group(0)
	label = ""
	for attr in ("text", "content-desc"):
		m = re.search(attr + r'="([^"]*)"', tag)
		if m and m.group(1).strip():
			label = m.group(1).strip()
			break
	if not label or label.lower() not in wants:
		continue
	m = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', tag)
	if not m:
		continue
	x1, y1, x2, y2 = (int(v) for v in m.groups())
	rank = wants.index(label.lower())
	if best is None or rank < best[0]:
		best = (rank, (x1 + x2) // 2, (y1 + y2) // 2, label)
if best:
	print("%d %d %s" % (best[1], best[2], best[3]))
R7QXPY
)
	if [ -z "$xy" ]; then
		return 1
	fi
	set -- $xy
	echo "Tapping '$3' at $1,$2 on the screen in front."
	adb shell input tap "$1" "$2"
	sleep 3
	return 0
}

installer_tap() {   # $1.. = labels
	installer_dump
	installer_tap_ready "$@"
}

# What the installer says when it will not take the file. Its wording varies by version and vendor,
# so the shapes are matched rather than one sentence.
installer_refused() {
	grep -qiE 'problem parsing|parse error|could not be parsed|not a valid package|invalid package|cannot be installed' /tmp/installer-ui.xml
}

installer_screen_text() {
	sed -n 's/.*text="\([^"]*\)".*/  \1/p' /tmp/installer-ui.xml | grep -v '^  $' | head -12
}

echo "=== through the installer: the step a person takes and no check had taken ==="
echo "What is in front: $(a11y_window | tr '\n' ' ')"

# Two ways the app hands the file over, and both have to be followed. A build without the
# background service starts the installer itself, so it appears on its own. A build with the service
# puts an Install action on its notification instead, and a person opens the shade and taps it - so
# if the installer has not appeared on its own by the time the file is ready, that is what this does.
notification_install() {
	echo "The app has not opened the installer itself, so this is the build that offers it from its notification. Opening the shade."
	adb shell cmd statusbar expand-notifications >/dev/null 2>&1 || true
	sleep 3
	if installer_tap "Download and install" "Install"; then
		sleep 3
		return 0
	fi
	echo "The shade had no Install action for the app. What it held:"
	installer_screen_text || true
	adb shell cmd statusbar collapse >/dev/null 2>&1 || true
	return 1
}

i=0
asked_notification=""
while [ "$i" -lt 60 ]; do
	FRONT=$(a11y_window)
	if echo "$FRONT" | grep -qi 'packageinstaller\|PackageInstaller'; then
		echo "Android's installer is in front, as it is after the app hands the file over."
		break
	fi
	if [ "$i" -eq 6 ] && echo "$FRONT" | grep -qi 'UpdateActivity'; then
		echo "The app is still on its own update screen; its log says:"
		adb logcat -d -s NvidiatorUpdate | grep -E 'UPDATE-(PATCH|DOWNLOAD|READY|CHANNEL)' | tail -4 | sed 's/^/  /'
	fi
	if [ "$i" -eq 12 ] && [ -z "$asked_notification" ]; then
		asked_notification=1
		notification_install || true
	fi
	i=$((i + 1))
	sleep 1
done
if ! a11y_window | grep -qi 'packageinstaller\|PackageInstaller'; then
	echo "::error::the app produced the published APK and Android's installer never opened, so the handoff did not happen at all. What was in front:"
	a11y_window | sed 's/^/  /'
	echo "  the app's log:"
	adb logcat -d -s NvidiatorUpdate | tail -12 | sed 's/^/  /'
	exit 1
fi

# The installer stages the file before it offers the button: InstallStaging is the screen while it
# reads and verifies what it was handed, which for a file this size is a few seconds. So the button
# is waited for rather than expected at once, and a screen that says the file will not parse is
# caught the moment it appears instead of being waited out.
tapped=""
i=0
while [ "$i" -lt 30 ]; do
	installer_dump
	if installer_refused; then
		echo "::error::Android's installer says it will not take the file the app built. What its screen says:"
		installer_screen_text || true
		echo "  the installer's tree, as read:"
		head -c 3000 /tmp/installer-ui.xml | sed 's/^/    /' || true
		echo "  what the platform logged about it:"
		adb logcat -d 2>/dev/null | grep -iE 'PackageInstaller|INSTALL_FAILED|PackageManager.*(parse|install)' | tail -20 | sed 's/^/    /' || true
		exit 1
	fi
	if installer_tap_ready "Update" "Install" "Update anyway"; then
		tapped=1
		break
	fi
	[ "$i" -eq 8 ] && echo "Still waiting for the installer's button; in front: $(a11y_window | tr '\n' ' ')"
	i=$((i + 1))
	sleep 2
done
if [ -z "$tapped" ]; then
	echo "::error::the installer was open for a minute and never offered Update or Install, so it could not be driven. Its last screen:"
	installer_screen_text || true
	echo "  the installer's tree, as read:"
	head -c 3000 /tmp/installer-ui.xml | sed 's/^/    /' || true
	echo "  what the platform logged about it:"
	adb logcat -d 2>/dev/null | grep -iE 'PackageInstaller|INSTALL_FAILED|PackageManager.*(parse|install)' | tail -15 | sed 's/^/    /' || true
	exit 1
fi

INSTALLED_NOW=""
i=0
while [ "$i" -lt 60 ]; do
	NOW_VERSION=$(adb shell dumpsys package "$PKG" 2>/dev/null | tr -d '\r' | grep -m1 versionName | sed 's/.*versionName=//')
	if [ "$NOW_VERSION" = "$RESULT_VERSION" ]; then
		INSTALLED_NOW="$NOW_VERSION"
		break
	fi
	i=$((i + 1))
	sleep 1
done

NOW_CODE=$(adb shell dumpsys package "$PKG" 2>/dev/null | tr -d '\r' | grep -m1 -o 'versionCode=[0-9]*' | cut -d= -f2)
echo "After the installer: versionName ${INSTALLED_NOW:-unknown}, versionCode ${NOW_CODE:-unknown} (it was ${BASE_CODE:-unknown})."

if [ -z "$INSTALLED_NOW" ]; then
	echo "::error::the installer was driven and the device still has $BASE_VERSION, not $RESULT_VERSION. What the platform said:"
	adb logcat -d 2>/dev/null | grep -iE 'PackageInstaller|INSTALL_FAILED|parsing the package|PackageManager.*(parse|install)' | tail -15 | sed 's/^/  /' || true
	installer_dump
	echo "  the installer's screen, as it was left:"
	installer_screen_text || true
	echo "  its tree:"
	head -c 3000 /tmp/installer-ui.xml | sed 's/^/    /' || true
	exit 1
fi
if [ -n "$BASE_CODE" ] && [ -n "$NOW_CODE" ] && [ "$NOW_CODE" -le "$BASE_CODE" ]; then
	echo "::error::the versionName says $RESULT_VERSION but the versionCode did not move: $BASE_CODE -> $NOW_CODE."
	exit 1
fi

echo "Patch check passed: a device running $BASE_VERSION downloaded the published $PATCH_BYTES byte patch, applied it, produced a file byte-identical to the published $RESULT_VERSION APK, handed it to Android's installer, and the device now runs $RESULT_VERSION (versionCode ${BASE_CODE:-?} -> ${NOW_CODE:-?})."
if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
	{
		echo "Patch check: $BASE_VERSION -> $RESULT_VERSION on $ABI"
		echo ""
		echo "- the app offered: $OFFERED"
		echo "- patch downloaded: $GOT_PATCH_BYTES bytes, sha256 $PATCH_SHA"
		echo "- result produced by the device: $PULLED_BYTES bytes, sha256 $PULLED_SHA"
		echo "- the published APK: $RESULT_BYTES bytes, sha256 $RESULT_SHA (identical)"
		echo "- the app reported no signature rejection"
		echo "- through Android's installer: the device now runs $INSTALLED_NOW, versionCode ${BASE_CODE:-?} -> ${NOW_CODE:-?}"
	} >> "$GITHUB_STEP_SUMMARY"
fi
