"""A pull request from a fork can be green without the repository's reporting key.

Run with Python 3:  python3 tests/test_fork_pull_requests.py

GitHub does not give a fork's pull request the repository's secrets, and NVDA_INGEST_KEY is one of
them. The APK step used to pass -PrequireIngest unconditionally, and verifyIngest throws when the
key is empty, so every contributor's run was red for a reason that was nothing to do with their
change. This checks the fix and, just as importantly, that the fix did not loosen the two places
where the key has to be there: a run of the repository's own, and a published release.

What is checked here: the decision step's own behaviour with the key present, absent on a pull
request, and absent on a push; that every gradle invocation takes its flags from that decision
rather than naming -PrequireIngest itself; that the publish job refuses an APK built without the
key; that verifyIngest is still wired to -PrequireIngest in build.gradle; that publishing is still
reachable only from a dispatch with the box ticked; and that CONTRIBUTING.md tells a contributor
what to expect.
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "android.yml")
GRADLE = os.path.join(ROOT, "build.gradle")
CONTRIBUTING = os.path.join(ROOT, "CONTRIBUTING.md")

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


with open(WORKFLOW, encoding="utf-8") as handle:
	workflow = handle.read()
with open(GRADLE, encoding="utf-8") as handle:
	gradle = handle.read()


def step_run(step_id):
	"""The shell of the step with this id: the lines after its `run: |`, unindented."""
	lines = workflow.splitlines()
	start = None
	for i, line in enumerate(lines):
		if line.strip() == "id: " + step_id:
			start = i
			break
	if start is None:
		return None
	for j in range(start, len(lines)):
		if lines[j].strip() == "run: |":
			body = []
			for line in lines[j + 1:]:
				if line.strip() and not line.startswith(" " * 10):
					break
				body.append(line[10:] if line.startswith(" " * 10) else "")
			return "\n".join(body)
	return None


def run_step(script, key, event):
	"""Run the decision step's shell the way the runner would, and report what it decided."""
	work = tempfile.mkdtemp()
	output = os.path.join(work, "output")
	summary = os.path.join(work, "summary")
	open(output, "w").close()
	open(summary, "w").close()
	env = dict(os.environ)
	env.update({
		"NVDA_INGEST_KEY": key,
		"GITHUB_EVENT_NAME": event,
		"GITHUB_OUTPUT": output,
		"GITHUB_STEP_SUMMARY": summary,
	})
	proc = subprocess.run(["sh", "-c", script], capture_output=True, text=True, env=env)
	with open(output, encoding="utf-8") as handle:
		decided = dict(line.split("=", 1) for line in handle.read().splitlines() if "=" in line)
	with open(summary, encoding="utf-8") as handle:
		summary_text = handle.read()
	return proc.returncode, decided, proc.stdout + proc.stderr, summary_text


script = step_run("ingest")

# --- the decision itself ------------------------------------------------------------------------

check("the build job has a step that decides about the reporting key", script is not None, True)

if script:
	code, decided, out, summary = run_step(script, "0123456789abcdef", "push")
	check("a push with the key requires it", code, 0)
	check("and passes -PrequireIngest", decided.get("flags"), "-PrequireIngest")
	check("and records that it did", decided.get("required"), "true")

	code, decided, out, summary = run_step(script, "0123456789abcdef", "pull_request")
	check("a pull request from this repository, which does have the key, still requires it", decided.get("flags"), "-PrequireIngest")

	code, decided, out, summary = run_step(script, "", "pull_request")
	check("a pull request without the key builds, rather than failing", code, 0)
	check("and passes no ingest flag", decided.get("flags"), "")
	check("and records that the key was not required", decided.get("required"), "false")
	check("it says in the log why the key is absent", "never given the repository's secrets" in out, True)
	check("it says so in the run summary too", "No reporting key in this build" in summary, True)
	check("and it points a contributor at the file that explains it", "CONTRIBUTING.md" in summary, True)

	code, decided, out, summary = run_step(script, "", "push")
	check("a push without the key still fails loudly", code, 1)
	check("with an error line, not a notice", "::error::No NVDA_INGEST_KEY in a push run" in out, True)
	check("and it does not pretend the build is usable", decided.get("required"), "false")

	code, decided, out, summary = run_step(script, "", "workflow_dispatch")
	check("a release run without the key fails too", code, 1)

# --- every build takes its flags from that decision ---------------------------------------------

gradlew = [line for line in workflow.splitlines() if "gradlew" in line and ("assembleRelease" in line or "assembleDebug" in line)]
# Four, not three: a run with a keystore builds the debug variant as well as the release one, because
# the emulator drives screens that only exist in a debug build.
check("there are four gradle build invocations to check", len(gradlew), 4)
check("every one of them takes its ingest flag from the decision",
	sum(1 for line in gradlew if "${{ steps.ingest.outputs.flags }}" in line), 4)
check("and none of them names -PrequireIngest itself",
	sum(1 for line in gradlew if "-PrequireIngest" in line), 0)
check("the build job passes the decision to the publish job",
	"ingest: ${{ steps.ingest.outputs.required }}" in workflow, True)

# --- publishing stays exactly as strict as it was -----------------------------------------------

check("the publish job refuses a build made without the key",
	"Refuse to publish a build made without the reporting key" in workflow, True)
check("and decides it from the build job's output, not from the dispatch",
	'[ "${{ needs.build.outputs.ingest }}" != "true" ]' in workflow, True)
check("publishing is still reachable only from a dispatch with the box ticked",
	"github.event_name == 'workflow_dispatch' && inputs.publish_release" in workflow, True)
check("the publish box is read in exactly one place, the job condition",
	workflow.count("inputs.publish_release"), 1)
check("the release-signed build still asks for the key when it is there",
	"-PrequireIngest" in workflow, True)
check("verifyIngest still refuses an empty key",
	"if (!key) {" in gradle and "No reporting key: set the NVDA_INGEST_KEY repository secret" in gradle, True)
check("and it is still wired to -PrequireIngest",
	"def requireIngest = project.hasProperty('requireIngest')" in gradle
	and "tasks.named('preBuild') { dependsOn 'verifyIngest' }" in gradle, True)

# --- the contributor is told what they will see -------------------------------------------------

check("CONTRIBUTING.md exists", os.path.isfile(CONTRIBUTING), True)
if os.path.isfile(CONTRIBUTING):
	with open(CONTRIBUTING, encoding="utf-8") as handle:
		contributing = handle.read()
	check("it names the key a fork's pull request does not get", "NVDA_INGEST_KEY" in contributing, True)
	check("it says a fork's pull request is expected to run without it", "fork's pull request" in contributing, True)
	check("it says what green means", "What green means" in contributing, True)
	check("and that the emulator and publish jobs do not run on a pull request",
		"emulator job" in contributing and "publish job" in contributing, True)

print("%d failed" % fails)
sys.exit(1 if fails else 0)
