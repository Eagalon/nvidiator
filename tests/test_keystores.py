"""The keystore script makes four keys that are really distinct, and prints no secret.

Run with Python 3:  python3 tests/test_keystores.py

Each channel has its own APK signing key, so the four keys this script makes are the thing that keeps
one channel's build from installing over another's. Two channels sharing an alias, a password or a
key would quietly undo that, and a password printed to the console would end up in a transcript or a
log. So what is checked here is the result rather than the intention: four keystores that open, four
distinct certificates, four distinct passwords, sixteen repository secrets, and a run whose output
contains none of them.

The test needs keytool, which comes with a JDK; it runs on every CI build, where Java is set up
before the Python tests. On a machine without a JDK it says so and skips rather than failing, because
the script itself refuses to run there too.
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
SCRIPT = os.path.join(ROOT, "tools", "make_keystores.py")

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


def checkTrue(label, value):
	check(label, bool(value), True)


if shutil.which("keytool") is None:
	print("PASS keytool is not on this machine, so the keystore script is not run here: True")
	print("")
	print("0 failed")
	sys.exit(0)

directory = tempfile.mkdtemp()
out = os.path.join(directory, "keys")
done = subprocess.run([sys.executable, SCRIPT, "--out", out, "--keysize", "2048"],
	capture_output=True, text=True)
output = done.stdout + done.stderr

check("the script succeeds", done.returncode, 0)

channels = ("stable", "rc", "beta", "dev")
for channel in channels:
	path = os.path.join(out, "nvidiator-%s.jks" % channel)
	checkTrue("there is a keystore for %s" % channel, os.path.isfile(path))
	check("and only its owner can read it", oct(os.stat(path).st_mode & 0o777), oct(0o600))

secretsPath = os.path.join(out, "secrets.env")
checkTrue("there is a secrets.env", os.path.isfile(secretsPath))
check("and only its owner can read it", oct(os.stat(secretsPath).st_mode & 0o777), oct(0o600))

values = {}
with open(secretsPath, encoding="utf-8") as handle:
	for line in handle:
		line = line.strip()
		if line and not line.startswith("#") and "=" in line:
			name, value = line.split("=", 1)
			values[name] = value

check("it writes sixteen repository secrets", len(values), 16)

aliases = [values.get("ANDROID_KEY_ALIAS_%s" % c.upper()) for c in channels]
passwords = [values.get("ANDROID_KEYSTORE_PASSWORD_%s" % c.upper()) for c in channels]
check("each channel has an alias", all(aliases), True)
check("and no two channels share one", len(set(aliases)), 4)
check("each channel has a password", all(passwords), True)
check("and no two channels share one", len(set(passwords)), 4)
check("each password is long enough to be worth having", min(len(p) for p in passwords), 32)

# The keystore and key passwords have to be the same value: a PKCS#12 keystore is protected by the
# one password, and a build that got them from different secrets would not open.
check("the key password is the keystore password", all(
	values.get("ANDROID_KEY_PASSWORD_%s" % c.upper()) == values.get("ANDROID_KEYSTORE_PASSWORD_%s" % c.upper())
	for c in channels), True)

blobs = [values.get("ANDROID_KEYSTORE_BASE64_%s" % c.upper()) for c in channels]
check("each channel has a base64 keystore for the repository secret", all(blobs), True)
check("and no two are the same", len(set(blobs)), 4)

# Four distinct certificates is the whole point: a build signed with one channel's key must not be
# able to install over another channel's.
fingerprints = set()
for channel in channels:
	listed = subprocess.run(["keytool", "-list", "-v", "-keystore",
		os.path.join(out, "nvidiator-%s.jks" % channel),
		"-storepass", values["ANDROID_KEYSTORE_PASSWORD_%s" % channel.upper()]],
		capture_output=True, text=True).stdout
	start = listed.find("SHA256:")
	fingerprints.add(listed[start:start + 100].strip())
check("the four certificates are all different", len(fingerprints), 4)

# Nothing secret may be printed: a password in the output is a password in a transcript.
check("the output contains no password", [p for p in passwords if p in output], [])
check("the output contains no base64 keystore", [b[:40] for b in blobs if b[:40] in output], [])

backup = os.path.join(out, "BACKUP.txt")
checkTrue("it writes what has to be backed up", os.path.isfile(backup))
with open(backup, encoding="utf-8") as handle:
	text = handle.read()
check("and names every keystore", [c for c in channels if "nvidiator-%s.jks" % c not in text], [])
checkTrue("and says the passwords go with them", "secrets.env" in text)

# A second run would be a new identity, which costs every install on that channel an uninstall.
again = subprocess.run([sys.executable, SCRIPT, "--out", out, "--keysize", "2048"],
	capture_output=True, text=True)
checkTrue("a second run is refused", again.returncode != 0)
checkTrue("and says why", "Refusing to make a second identity" in (again.stdout + again.stderr))

noRepo = subprocess.run([sys.executable, SCRIPT, "--out", out, "--set-secrets"],
	capture_output=True, text=True)
checkTrue("--set-secrets without --repo is refused", noRepo.returncode != 0)

shutil.rmtree(directory, ignore_errors=True)

print("")
print("%d failed" % fails)
sys.exit(1 if fails else 0)
