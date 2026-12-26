#!/usr/bin/env python3
"""Makes the four release keystores, one per channel, and the repository secrets that go with them.

	python3 tools/make_keystores.py --out ~/nvidiator-keys
	python3 tools/make_keystores.py --out ~/nvidiator-keys --set-secrets --repo Eagalon/nvidiator

Each channel has its own APK signing key, because a key is an app's identity to Android: a build
signed with another channel's key cannot install over it. That is the point - a dev build cannot
land on a stable install, and a stable build cannot overwrite a dev one - and the cost is the other
side of the same coin: moving between channels is an uninstall and a fresh install, never an in-app
update. See docs/update-channels.md.

What it makes, in the directory it is given: nvidiator-stable.jks, nvidiator-rc.jks,
nvidiator-beta.jks and nvidiator-dev.jks, each a PKCS#12 keystore with its own alias
(nvidiator-stable and so on), its own 32-character password, and a 4096-bit RSA key valid for 10000
days. Beside them, secrets.env holds the sixteen values the repository secrets need, and BACKUP.txt
says what has to be kept. No password and no base64 blob is printed: they are written to that file,
readable by its owner only, and --set-secrets puts them into the repository without either being
printed or pasted anywhere.

What must be backed up, and where: the four .jks files and secrets.env, offline, in a password
manager or vault, with a second copy somewhere else. They are each channel's identity. If a keystore
and its password are lost, no future build can update that channel's installs - Android only
replaces an app with one signed by the same key - and the only recovery is a new key with every
person on that channel uninstalling and installing again. Anyone holding the keystore and its
password can sign a build that installs over it, so it is a secret in the ordinary sense.

Running it again is refused rather than quietly making a second identity. To start over, delete the
directory and accept that the change is an uninstall for everyone.
"""
import argparse
import base64
import os
import re
import secrets
import shutil
import string
import subprocess
import sys

#: The channels, in the order docs/update-channels.md lists them.
CHANNELS = ("stable", "rc", "beta", "dev")

#: The secrets the workflow reads, per channel. Suffixing the plain names is how a channel with its
#: own key is told from the single-key repository of before the split.
SECRETS = (
	("ANDROID_KEYSTORE_BASE64_%s", "keystore, base64"),
	("ANDROID_KEYSTORE_PASSWORD_%s", "the keystore's password"),
	("ANDROID_KEY_ALIAS_%s", "the key's alias"),
	("ANDROID_KEY_PASSWORD_%s", "the key's password"),
)

ALPHABET = string.ascii_letters + string.digits
PASSWORD_LENGTH = 32

BACKUP = """What has to be backed up, and where
===================================

Files, all of them in this directory:

  nvidiator-stable.jks   the stable channel's key
  nvidiator-rc.jks       the rc channel's key
  nvidiator-beta.jks     the beta channel's key
  nvidiator-dev.jks      the dev channel's key
  secrets.env            their passwords, aliases and the base64 blobs the repository secrets take

Where: offline, in a password manager or vault, with a second copy somewhere else. Not in this
directory on the machine that built them, and not in the repository.

Why: a keystore is a channel's identity to Android. A build signed with a different key cannot
install over an install of the old one, so losing a keystore means no future build can ever update
that channel's installs; the only recovery is a new key, and every person on that channel
uninstalling and installing again. Anyone who has the keystore and its password can sign a build
that installs over it, which is why it is a secret and not just a file.

What is not needed after the repository secrets are set: nothing in this directory is read by a
build. CI writes the keystore from the secret each time.
"""


def fail(message):
	print("::error::" + message)
	sys.exit(1)


def password():
	return "".join(secrets.choice(ALPHABET) for _ in range(PASSWORD_LENGTH))


def alias(channel):
	return "nvidiator-" + channel


def keytool(args, keytool_path, storePassword):
	"""Run keytool, with the store password passed in the environment rather than on the command
	line, where every process on the machine could read it."""
	environ = dict(os.environ)
	environ["NVDA_KEYSTORE_PASS"] = storePassword
	command = [keytool_path] + list(args)
	full = subprocess.run(command, capture_output=True, text=True, env=environ)
	if full.returncode != 0:
		fail("keytool %s failed: %s" % (" ".join(args[:2]), (full.stderr or full.stdout).strip()))
	return full.stdout + full.stderr


def fingerprint(output):
	m = re.search(r"SHA256:\s*([0-9A-Fa-f:]{95})", output)
	return m.group(1).replace(":", "").upper() if m else ""


def make(outDir, channel, keytool_path, keysize, validity):
	path = os.path.join(outDir, "nvidiator-%s.jks" % channel)
	pw = password()
	keytool([
		"-genkeypair",
		"-keystore", path,
		"-storetype", "PKCS12",
		"-alias", alias(channel),
		"-keyalg", "RSA",
		"-keysize", str(keysize),
		"-validity", str(validity),
		"-dname", "CN=Nvidiator %s, O=Nvidiator, C=PK" % channel,
		"-storepass:env", "NVDA_KEYSTORE_PASS",
		"-keypass:env", "NVDA_KEYSTORE_PASS",
		"-noprompt",
	], keytool_path, pw)
	listed = keytool(["-list", "-v", "-keystore", path, "-storepass:env", "NVDA_KEYSTORE_PASS"],
		keytool_path, pw)
	if "PrivateKeyEntry" not in listed:
		fail("keytool made %s but it holds no private key entry, so it cannot sign anything." % path)
	if alias(channel) not in listed:
		fail("%s does not carry the alias %s." % (path, alias(channel)))
	finger = fingerprint(listed)
	if not finger:
		fail("%s cannot be read back with its own password, so the keystore is not usable." % path)
	os.chmod(path, 0o600)
	with open(path, "rb") as handle:
		blob = base64.b64encode(handle.read()).decode("ascii")
	return {"channel": channel, "path": path, "alias": alias(channel), "password": pw,
		"fingerprint": finger, "base64": blob}


def writeSecrets(outDir, made):
	path = os.path.join(outDir, "secrets.env")
	lines = ["# The repository secrets for Nvidiator's four channels.",
		"# Set them with: python3 tools/make_keystores.py --out DIR --set-secrets --repo OWNER/REPO",
		"# or by hand in the repository settings. Keep this file with the keystores; see BACKUP.txt.", ""]
	for item in made:
		for name, _ in SECRETS:
			key = name % item["channel"].upper()
			if key.startswith("ANDROID_KEYSTORE_BASE64"):
				value = item["base64"]
			elif key.startswith("ANDROID_KEYSTORE_PASSWORD"):
				value = item["password"]
			elif key.startswith("ANDROID_KEY_ALIAS"):
				value = item["alias"]
			else:
				value = item["password"]
			lines.append("%s=%s" % (key, value))
		lines.append("")
	with open(path, "w", encoding="utf-8") as handle:
		handle.write("\n".join(lines))
	os.chmod(path, 0o600)
	return path


def setSecrets(path, repo):
	"""Put every value in secrets.env into the repository, without printing any of them."""
	if shutil.which("gh") is None:
		fail("--set-secrets needs the gh command on the PATH; set the secrets from %s by hand instead." % path)
	with open(path, encoding="utf-8") as handle:
		pairs = [line.strip().split("=", 1) for line in handle
			if "=" in line and not line.startswith("#")]
	done = 0
	for name, value in pairs:
		full = subprocess.run(["gh", "secret", "set", name, "--repo", repo],
			input=value, capture_output=True, text=True)
		if full.returncode != 0:
			fail("gh secret set %s failed: %s" % (name, (full.stderr or full.stdout).strip()))
		done += 1
	print("Set %d repository secrets on %s. Their values were not printed." % (done, repo))


def main(argv=None):
	ap = argparse.ArgumentParser(description="Make one release keystore per update channel.")
	ap.add_argument("--out", required=True, help="directory to write the keystores into")
	ap.add_argument("--keytool", default="keytool", help="the keytool to use (default: keytool)")
	ap.add_argument("--keysize", type=int, default=4096, help="RSA key size (default 4096)")
	ap.add_argument("--validity", type=int, default=10000, help="days the key is valid (default 10000)")
	ap.add_argument("--set-secrets", action="store_true",
		help="also put the values into the repository secrets with gh")
	ap.add_argument("--repo", default="", help="OWNER/REPO for --set-secrets")
	args = ap.parse_args(argv)

	if shutil.which(args.keytool) is None:
		fail("%s is not on the PATH. It comes with a JDK: install one, or name it with --keytool."
			% args.keytool)
	if args.set_secrets and not args.repo:
		fail("--set-secrets needs --repo OWNER/REPO.")

	outDir = os.path.abspath(os.path.expanduser(args.out))
	os.makedirs(outDir, exist_ok=True)
	secretsPath = os.path.join(outDir, "secrets.env")
	existing = [c for c in CHANNELS if os.path.exists(os.path.join(outDir, "nvidiator-%s.jks" % c))]
	if existing:
		# The keys are made once. Running this again would be a new identity for that channel, which
		# costs every install on it an uninstall, so it is refused rather than done quietly.
		if args.set_secrets and len(existing) == len(CHANNELS) and os.path.exists(secretsPath):
			setSecrets(secretsPath, args.repo)
			return 0
		fail("%s already holds a keystore for %s. Refusing to make a second identity: a new key "
			"means every install on that channel has to be uninstalled. Delete the directory if that "
			"is really what you want, or pass --set-secrets to set the repository secrets from the "
			"secrets.env that is already there." % (outDir, ", ".join(existing)))

	made = []
	for channel in CHANNELS:
		made.append(make(outDir, channel, args.keytool, args.keysize, args.validity))

	# Two channels sharing an alias or a password would be a mistake nobody would notice until a
	# build signed with one installed over the other, so it is checked rather than assumed.
	for field in ("alias", "password", "fingerprint"):
		values = [item[field] for item in made]
		if len(set(values)) != len(values):
			fail("two channels share a %s, which would let one channel's build install over "
				"another's. Nothing written is usable; delete %s and run again." % (field, outDir))

	secretsPath = writeSecrets(outDir, made)
	with open(os.path.join(outDir, "BACKUP.txt"), "w", encoding="utf-8") as handle:
		handle.write(BACKUP)

	print("Made %d keystores in %s." % (len(made), outDir))
	print("")
	print("%-8s %-28s %-18s %s" % ("channel", "keystore", "alias", "certificate SHA-256"))
	for item in made:
		print("%-8s %-28s %-18s %s" % (item["channel"], os.path.basename(item["path"]),
			item["alias"], item["fingerprint"]))
	print("")
	print("Passwords and the base64 blobs are in %s (readable by you only). They are not printed." % secretsPath)
	print("Back up the four .jks files and %s, offline, with a second copy: %s" % (
		os.path.basename(secretsPath), os.path.join(outDir, "BACKUP.txt")))
	print("")
	if args.set_secrets:
		setSecrets(secretsPath, args.repo)
	else:
		print("To put them into the repository without printing them, run this again with")
		print("  --set-secrets --repo OWNER/REPO")
		print("(it reads %s and makes no new key), or set them by hand." % os.path.basename(secretsPath))
	return 0


if __name__ == "__main__":
	sys.exit(main())
