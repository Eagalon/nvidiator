# Sending a change to Nvidiator

Fork the repository, make a branch, and open a pull request against `dev`. `dev` is what CI builds
and what the next build comes from; `main` carries only what has been deliberately put there.

## What runs on your pull request

Every pull request gets one job, **Build the APKs**, on its latest commit:

- the Python tests listed in `.github/workflows/android.yml`
- the Java tests for the decision classes, `sh tests/java/run.sh`
- the version check, `tools/check_version.py`
- the changelog and README check, `tools/changelog.py --check`
- the eSpeak NG and liblouis builds, cached between runs
- the APK build itself, then `tools/check-manifests.sh` on the merged manifests

The emulator job and the publish job do not run on a pull request. The emulator job files a real
ticket and runs only for a push to `dev` or a release run. Publishing is manual and runs only from
the repository owner's dispatch.

## Why there is no failure about the reporting key

The app files a bug report with a key that is kept out of the source tree and passed to the build as
the `NVDA_INGEST_KEY` secret. GitHub does not give a fork's pull request this repository's secrets,
so the key is not in your run, and the build does not ask for it: it compiles and runs every check
that does not need it. That is expected, and it is not a fault in your change.

What follows from it: the APK your pull request builds cannot file a bug report. The key is injected
when a release is built, and the publish job refuses an APK built without it, so nothing that
reaches a person has reporting switched off.

If a run of the repository's own has no key, it fails on purpose, because a build of this
repository must be able to report. If you see that failure on your pull request, it is this
repository's problem rather than yours. Say so on the pull request.

## What green means

Green on **Build the APKs** for your latest commit means everything that can be checked without a
phone passed: it compiles, the tests pass, the version and the changelog agree, and the manifests are
right. Nothing is claimed about how the app behaves on a device, because no job can check that, and
the run's summary says plainly whether the reporting key was in the build.

## What happens to your commit

It goes into `dev` unchanged: your commit, your message, your name as the author. If the change
needs something of ours on top, that is a separate commit of ours, never an edit to yours. You are
named in the release notes for what your change fixed, and the note says which pull request it came
from.

Do not add secrets, keys or tokens to the repository, and do not put one in a commit message or a
pull request body.
