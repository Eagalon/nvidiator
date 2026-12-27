"""The emulator checks cannot hang the job.

Run with Python 3:  python3 tests/test_emulator_runner.py

On 26 December 2026 four runs in a row entered the emulator step and never left it: the log of the
first ends on "Installing the Navigation Sound Effects add-on from the app's own library." and then
says nothing for fifty-five minutes, until it was cancelled. Nothing in the checks had a timeout, so
an adb call that never returned held the run open and the job could not tell that from slow work.

tools/emulator-run-checks.sh puts a bound on both: every adb call goes through a shim that kills it
after ADB_TIMEOUT seconds, and every check runs under its own limit. This drives that script with a
fake adb and stub checks, so the bounds are proved without a device:

- an adb that never answers is killed at ADB_TIMEOUT, and the output says so
- a check that hangs on its own is killed at its limit, and the output names it
- a check that fails is named, and the next check still runs
- a machine with no adb at all says so rather than reporting a green run
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
RUNNER = os.path.join(ROOT, "tools", "emulator-run-checks.sh")

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


def contains(label, haystack, needle):
	check(label, needle in haystack, True)


def run(args, path_prefix, env_extra, timeout=60):
	env = dict(os.environ)
	env["PATH"] = path_prefix + ":" + env.get("PATH", "")
	env.update(env_extra)
	done = subprocess.run(["sh", RUNNER] + args, cwd=ROOT, env=env, timeout=timeout,
		stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
	return done.returncode, done.stdout.decode("utf-8", "replace")


def write(path, body, mode=0o755):
	with open(path, "w", encoding="utf-8") as f:
		f.write(body)
	os.chmod(path, mode)


work = tempfile.mkdtemp(prefix="emulator-runner-")
try:
	bin_dir = os.path.join(work, "bin")
	os.makedirs(bin_dir)

	# An adb that never answers, which is what an emulator that has died looks like from outside.
	write(os.path.join(bin_dir, "adb"), "#!/bin/sh\nsleep 600\n")

	# A check that calls adb and nothing else: the bound on one adb call is what must stop it.
	adb_check = os.path.join(work, "stub-adb-check.sh")
	write(adb_check, "#!/bin/sh\necho 'asking adb something'\nadb shell am start -W -n a/b\n"
		"echo 'this line must never be reached'\n")
	started = time.time()
	rc, out = run([adb_check], bin_dir, {"ADB_TIMEOUT": "2", "EMULATOR_CHECK_LIMIT": "30"})
	elapsed = time.time() - started
	check("an adb that never answers fails the check", rc, 1)
	contains("and the failure says adb did not answer", out, "did not answer within 2s")
	contains("and the evidence is printed", out, "adb devices:")
	contains("and a check that lost adb is not called a pass", out, "lost adb partway through")
	contains("and the summary names it", out, "emulator checks that did not pass: stub-adb-check(lost adb)")
	check("and the whole thing is over in seconds, not minutes", elapsed < 40, True)

	# A check that hangs without touching adb: the per-check limit is what must stop it.
	hang_check = os.path.join(work, "stub-hang-check.sh")
	write(hang_check, "#!/bin/sh\necho 'this one just waits'\nsleep 600\n")
	rc, out = run([hang_check], bin_dir, {"EMULATOR_CHECK_LIMIT": "3"})
	check("a check that hangs fails the job", rc, 1)
	contains("and it is named as hung", out, "stub-hang-check hung: it was still running after 3s")
	contains("and the job names what did not pass", out, "emulator checks that did not pass: stub-hang-check(hung after 3s)")

	# A failing check is named, and does not stop the one after it.
	fail_check = os.path.join(work, "stub-fail-check.sh")
	pass_check = os.path.join(work, "stub-pass-check.sh")
	write(fail_check, "#!/bin/sh\necho 'this one says no'\nexit 3\n")
	write(pass_check, "#!/bin/sh\necho 'this one says yes'\n")
	rc, out = run([fail_check, pass_check], bin_dir, {"EMULATOR_CHECK_LIMIT": "30"})
	check("one failing check fails the job", rc, 1)
	contains("and it is named with its exit code", out, "stub-fail-check failed with exit 3")
	contains("and the next check still runs", out, "this one says yes")
	contains("and the summary names only the one that failed",
		out, "emulator checks that did not pass: stub-fail-check(exit 3)")

	# Everything passing is the only green.
	rc, out = run([pass_check], bin_dir, {"EMULATOR_CHECK_LIMIT": "30"})
	check("all checks passing is green", rc, 0)
	contains("and it says so", out, "All emulator checks passed.")

	# The emulator has an engine installed but no default one, and the app's fifteen-second
	# no-speech guard then turns the reader off mid-check. tools/emulator-voice.sh sets the
	# default by the package the image actually has and reads it back.
	voice_dir = os.path.join(work, "voice-bin")
	os.makedirs(voice_dir)
	state = os.path.join(work, "synth-state")
	write(os.path.join(voice_dir, "adb"), """#!/bin/sh
case "$*" in
	"shell settings get secure tts_default_synth")
		cat "$FAKE_SYNTH" 2>/dev/null || echo null ;;
	"shell settings put secure tts_default_synth"*)
		if [ "${FAKE_TAKES:-1}" = "1" ]; then
			for a in "$@"; do last=$a; done
			echo "$last" > "$FAKE_SYNTH"
		fi ;;
	"shell pm list packages")
		echo "package:com.irondonkey.nvidiator.sidebyside"
		echo "package:com.google.android.tts" ;;
esac
exit 0
""")
	driver = os.path.join(work, "voice-driver.sh")
	write(driver, '#!/bin/sh\n. "$1"\nshift\nensure_voice\n')
	def run_voice(extra):
		env = dict(os.environ)
		env["PATH"] = voice_dir + ":" + env.get("PATH", "")
		env["FAKE_SYNTH"] = state
		env.update(extra)
		done = subprocess.run(["sh", driver, os.path.join(ROOT, "tools", "emulator-voice.sh")],
			cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
		return done.returncode, done.stdout.decode("utf-8", "replace")
	if os.path.exists(state):
		os.remove(state)
	rc, out = run_voice({})
	contains("the voice helper sets the engine the image has", out,
		"Default speech engine: null -> com.google.android.tts (asked for com.google.android.tts)")
	check("and it does not fail the check by itself", rc, 0)
	if os.path.exists(state):
		os.remove(state)
	rc, out = run_voice({"FAKE_TAKES": "0"})
	contains("and a default that will not take is a loud error", out,
		"the default speech engine would not take: asked for com.google.android.tts, the device still says null")

	# A machine with no adb is a loud failure, not a green run.
	bare = os.path.join(work, "bare")
	os.makedirs(bare)
	for name in ("sh", "timeout", "mktemp", "rm", "date", "basename", "cat", "chmod", "sed",
			"grep", "head", "ps", "sleep", "echo"):
		found = shutil.which(name)
		if found:
			os.symlink(found, os.path.join(bare, name))
	rc, out = run([pass_check], bare, {})
	check("no adb on the machine fails the job", rc, 1)
	contains("and says the emulator cannot be driven", out, "no adb on PATH")
finally:
	shutil.rmtree(work, ignore_errors=True)

print(fails + 1 and "" or "", end="")
print("0 failed" if fails == 0 else "%d failed" % fails)
sys.exit(0 if fails == 0 else 1)
