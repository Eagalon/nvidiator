#!/bin/sh
# Runs the emulator checks with a bound on every wait, so a check that sticks fails the job in
# minutes with evidence instead of holding the run open until someone cancels it.
#
# Why this exists: on 26 December 2026 four runs in a row (two on dev, one on main, one release)
# entered the emulator step and never left it. The log of the first of them ends on the line
# "Installing the Navigation Sound Effects add-on from the app's own library." and then says
# nothing for fifty-five minutes until it was cancelled. Nothing in the checks had a timeout: an
# `adb shell am start -W` that never returns, or an `adb` call against an emulator that has died,
# waits for ever, and the job has no way to tell that from slow work.
#
# So every adb call in every check goes through a shim that kills it after ADB_TIMEOUT seconds and
# prints what the machine looked like, and every check as a whole runs under its own timeout. A
# stuck check now costs at most that limit and names itself in the failure.
#
#   sh tools/emulator-run-checks.sh                 # every check, in the order the job needs
#   sh tools/emulator-run-checks.sh tools/x.sh      # just that one, for working on it
#
# EMULATOR_CHECK_LIMIT overrides every per-check limit (the tests use it), ADB_TIMEOUT overrides
# the bound on one adb call.
set -u

HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/.." && pwd)
cd "$ROOT" || exit 1

ADB_TIMEOUT=${ADB_TIMEOUT:-90}

REAL_ADB=$(command -v adb || true)
if [ -z "$REAL_ADB" ]; then
	echo "::error::no adb on PATH. The emulator cannot be driven, and nothing here is a result about the app."
	exit 1
fi

# The shim: every adb call the checks make goes through this, and none of them can wait for ever.
SHIM=$(mktemp -d)
trap 'rm -rf "$SHIM"' EXIT
cat > "$SHIM/adb" <<EOF
#!/bin/sh
# Read at call time, not baked in: a check whose device calls are expected to be slow or wedged can
# lower it for its own phase, and the shim will use that.
timeout --kill-after=10 "\${ADB_TIMEOUT:-$ADB_TIMEOUT}" "$REAL_ADB" "\$@"
rc=\$?
if [ "\$rc" -eq 124 ] || [ "\$rc" -eq 137 ]; then
	# A check that lost adb is not a pass, whatever its own exit code says: the checks read the
	# device, and a check that could not read it has proved nothing.
	: > "$SHIM/adb-killed"
	echo "::error::adb \$* did not answer within \${ADB_TIMEOUT:-$ADB_TIMEOUT}s, so it was killed."
	echo "  adb devices:"; timeout 5 "$REAL_ADB" devices 2>&1 | sed 's/^/    /'
	echo "  emulator processes:"; ps -ef | grep -i qemu-system | grep -v grep | head -3 | sed 's/^/    /'
	echo "  the app on the device:"; timeout 5 "$REAL_ADB" shell pidof "\${PKG:-com.irondonkey.nvidiator}" 2>&1 | sed 's/^/    /'
	exit 1
fi
exit \$rc
EOF
chmod +x "$SHIM/adb"
PATH="$SHIM:$PATH"
export PATH

# The evidence worth having when something hangs: is the device still there, what was the app
# doing, and is the emulator process alive at all.
evidence() {
	echo "--- adb devices"
	timeout 10 "$REAL_ADB" devices 2>&1 | sed 's/^/  /'
	echo "--- logcat, last 40 lines"
	timeout 15 "$REAL_ADB" logcat -d -t 40 2>&1 | sed 's/^/  /'
	echo "--- emulator processes"
	ps -ef | grep -i qemu-system | grep -v grep | head -3 | sed 's/^/  /'
}

# Each check gets the time it needs when it works: the update check pulls a 120 MB APK through the
# emulator, and the install check builds the app's state from nothing.
limit_for() {
	if [ -n "${EMULATOR_CHECK_LIMIT:-}" ]; then
		echo "$EMULATOR_CHECK_LIMIT"
		return
	fi
	case "$(basename "$1")" in
		# The feed download plus the installer round: the download, the notification, and up to
		# ninety seconds waiting for the installer to finish.
		emulator-update-check.sh) echo 1200 ;;
		# Up to seventy swipes, each one followed by speech.
		emulator-boundary-check.sh) echo 600 ;;
		# A 6.6 MB patch through the emulator, then 118 MB of streaming apply.
		# Nine minutes: the patch itself, then the installer and up to a minute for the device to
		# report the new build as installed.
		emulator-patch-check.sh) echo 1020 ;;
		# Two published APKs downloaded, installed, and updated through the installer.
		emulator-install-update-check.sh) echo 1500 ;;
		emulator-addon-check.sh) echo 480 ;;
		emulator-install-check.sh) echo 420 ;;
		emulator-about-check.sh|emulator-settings-check.sh) echo 300 ;;
		# Up to a hundred seconds with no voice at all, then the engine back and the reader watched
		# twenty-five seconds to prove the net leaves a working reader alone.
		emulator-speech-net-check.sh) echo 420 ;;
		# Two rounds of up to forty seconds waiting for the guard to notice, plus a speech wait each.
		emulator-reader-guard-check.sh) echo 420 ;;
		*) echo 240 ;;
	esac
}

failed=""

# Every check that reads the accessibility tree reads words, so the app has to be in English. One
# check is about the language itself and sets whatever it needs; it is left alone. The language is
# a preference, so it is written through the app's own debug door before the check starts, and the
# check then starts the app the way it always does. Without this, a check that ran after the
# settings check searched a French screen for English words and waited for a label that could never
# appear - which is what happened on the run at 9b5316f.
reset_language() {
	case "$(basename "$1")" in
		*settings-check.sh) return 0 ;;
	esac
	pkg=${PKG:-com.irondonkey.nvidiator.sidebyside}
	door=${DOOR:-com.irondonkey.nvidiator.DebugTrampoline}
	# A device that is not answering is the check's problem to report, not this one's: probe first so
	# a dead emulator does not spend the check's time budget here.
	if ! ADB_TIMEOUT=2 adb shell true >/dev/null 2>&1; then
		rm -f "$SHIM/adb-killed"
		echo "The device did not answer, so its language was left as it was."
		return 0
	fi
	# Five seconds each, and the "lost adb" marker cleared afterwards: a device that cannot answer
	# this is not a reason to fail a check, because the check itself says so if it matters. The
	# bound is set per call so it cannot shorten every other adb call in the check.
	ADB_TIMEOUT=5 adb shell am force-stop "$pkg" >/dev/null 2>&1 || true
	ADB_TIMEOUT=5 adb shell am start -W -n "$pkg/$door" --es target setpref \
		--es key language --es value en >/dev/null 2>&1 || true
	ADB_TIMEOUT=5 adb shell am force-stop "$pkg" >/dev/null 2>&1 || true
	rm -f "$SHIM/adb-killed"
	echo "The app's language is English for this check, so a tree of words can be read."
}

run_check() {
	script=$1
	name=$(basename "$script" .sh)
	limit=$(limit_for "$script")
	echo "=== $name: starting, limit ${limit}s ==="
	start=$(date +%s)
	case "$script" in
		/*) path=$script ;;
		*) path=$ROOT/$script ;;
	esac
	rm -f "$SHIM/adb-killed"
	reset_language "$path"
	timeout --kill-after=30 "$limit" sh "$path"
	rc=$?
	secs=$(( $(date +%s) - start ))
	if [ "$rc" -eq 0 ] && [ -f "$SHIM/adb-killed" ]; then
		echo "::error::$name lost adb partway through, so it proved nothing even though it ended without an error."
		failed="$failed $name(lost adb)"
		return 1
	fi
	if [ "$rc" -eq 0 ]; then
		echo "=== $name: passed in ${secs}s ==="
		return 0
	fi
	if [ "$rc" -eq 124 ] || [ "$rc" -eq 137 ]; then
		echo "::error::$name hung: it was still running after ${limit}s and was killed. What the machine looked like:"
		evidence
		failed="$failed $name(hung after ${limit}s)"
	else
		echo "::error::$name failed with exit $rc after ${secs}s"
		# The dump the check was looking at, not a sentence about what it could not find: a check
		# that says "no node was found" when it read an empty file costs more than the bug.
		for f in /tmp/addon-panel.txt /tmp/settings-a11y.txt; do
			[ -f "$f" ] || continue
			echo "  the last tree it read, $f:"
			sed 's/^/    /' "$f" | head -20
		done
		failed="$failed $name(exit $rc)"
	fi
	return 1
}

# The drop probe replaces the checks when it is asked for: it is not a check, it is an experiment,
# and it wants the emulator to itself.
if [ -n "${DROP_PROBE:-}" ]; then
	exec sh tools/emulator-drop-probe.sh $DROP_PROBE
fi

if [ "$#" -gt 0 ]; then
	checks="$*"
else
	# The order matters, and the reasons are in the job's own comment: the install check is what
	# installs the app, the About check runs before the update check because the update pulls a
	# 120 MB APK through the emulator and the machine is loaded afterwards.
	checks="tools/emulator-install-check.sh
tools/emulator-editor-check.sh
tools/emulator-settings-check.sh
tools/emulator-addon-check.sh
tools/emulator-launch-check.sh
tools/emulator-about-check.sh
tools/emulator-update-check.sh
tools/emulator-crash-check.sh
tools/emulator-speech-net-check.sh
tools/emulator-reader-guard-check.sh"
	# The boundary check is out of the list, and stays out until someone asks for it. It ran nine
	# times and every single failure was the instrument, not the app: the add-ons permission dialog
	# swallowing the swipes, a 120 ms flick the app reads as a fling rather than a swipe, the
	# navigator left on a node the prompt had just closed, the main window mistaken for a wx
	# window. Each fix taught it one more thing about driving a screen reader on an emulator and
	# cost a run, and the behaviour it guards - the line on the swipe past the end, the wrap on the
	# second - is one a person checks on a phone in seconds. Put it back only when someone takes on
	# making the emulator deliver a gesture the app acts on every time; until then run it by name:
	#   tools/emulator-run-checks.sh tools/emulator-boundary-check.sh
	# The patch check replaces the installed app with a published build, and finishes by installing
	# a second published build over it, so it runs only when asked for, and last: everything above is
	# about the build this run made.
	if [ "${PATCH_CHECK:-}" = "true" ]; then
		checks="$checks
tools/emulator-patch-check.sh"
	fi
	# This one installs a published build and then updates it to the newest published build, so it
	# leaves a published build on the device too. Same rule: only when asked, and last.
	if [ "${INSTALL_UPDATE_CHECK:-}" = "true" ]; then
		checks="$checks
tools/emulator-install-update-check.sh"
	fi
fi

rm -f /tmp/a11y-restores.log
for script in $checks; do
	# One check failing does not hide the next one's result: every check runs, and the job fails
	# at the end naming all of the ones that did not pass.
	run_check "$script" || true
done

# The reader drop, counted rather than buried: how often a check had to put the reader back, and how
# often the app's guard had said something about the reader leaving when it did. A restore with no
# guard line is the interesting one - it means the app did not notice the reader go, which is the
# case the guard exists for. A published build older than the guard has no line by definition, which
# is why the counts are printed rather than asserted.
if [ -f /tmp/a11y-restores.log ]; then
	RESTORES=$(wc -l < /tmp/a11y-restores.log | tr -d ' ')
	# grep exits 1 when it counts nothing, so the count is taken and defaulted rather than `|| echo`,
	# which would print a second number.
	WITH_GUARD=$(grep -vc ' nothing$' /tmp/a11y-restores.log 2>/dev/null); [ -n "$WITH_GUARD" ] || WITH_GUARD=0
	WITHOUT=$(grep -c ' nothing$' /tmp/a11y-restores.log 2>/dev/null); [ -n "$WITHOUT" ] || WITHOUT=0
	echo "Reader restores this run: $RESTORES. With a READER-GONE line from the app: $WITH_GUARD. Without one: $WITHOUT."
	sed 's/^/  /' /tmp/a11y-restores.log
	if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
		{
			echo ""
			echo "Reader restores: $RESTORES ($WITH_GUARD with the app's READER-GONE line, $WITHOUT without)"
			sed 's/^/  - /' /tmp/a11y-restores.log
		} >> "$GITHUB_STEP_SUMMARY"
	fi
else
	echo "Reader restores this run: none. No check lost the reader."
fi

if [ -n "$failed" ]; then
	echo "::error::emulator checks that did not pass:$failed"
	exit 1
fi
echo "All emulator checks passed."
