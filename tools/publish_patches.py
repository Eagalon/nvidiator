#!/usr/bin/env python3
"""Publishes update patches for a release: one diff per ABI, plus the manifest the app reads.

    python3 tools/publish_patches.py --repo Eagalon/nvidiator --gh-token "$GH_TOKEN" \\
        --patch-token "$NVDA_PATCH_TOKEN" --workdir /tmp/patches \\
        --upload https://ttbot.cinovasoft.com/nvidiator-updates

Run by the publish job after the release exists. It takes the newest release and the one before it,
downloads their APKs for each ABI, builds a patch from the older to the newer with
tools/make_patch.py, and uploads each patch and the manifest to the patch host.

Three rules it keeps, because a wrong patch is worse than a big download:
  - a patch is only published when it is meaningfully smaller than the APK (tools/make_patch.py
    decides that, at 75% of the APK);
  - a patch names the exact base build it applies to, and the app refuses any other base;
  - nothing here can fail the release. The publish job has already created it by the time this
    runs, and the app falls back to the full download when there is no patch.

The manifest is merged with what the host already has, so the patches for older pairs stay
available to someone who is a build behind. See docs/patch-updates.md.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_patch  # noqa: E402

MANIFEST = "manifest.json"
API = "https://api.github.com"
ABIS = ("arm64-v8a", "x86_64", "universal")


def _api(path, token):
    req = urllib.request.Request(API + path, headers={
        "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + token,
        "User-Agent": "nvidiator-release",
    })
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def _download(url, path, token):
    req = urllib.request.Request(url, headers={
        "Accept": "application/octet-stream",
        "Authorization": "Bearer " + token,
        "User-Agent": "nvidiator-release",
    })
    with urllib.request.urlopen(req, timeout=600) as r, open(path, "wb") as out:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)
    return path


def _abiOf(name):
    low = name.lower()
    for abi in ABIS:
        if abi in low:
            return abi
    return None


def _slug(text):
    """A name the patch host accepts: letters, digits, dot, dash and underscore only."""
    return re.sub(r"[^A-Za-z0-9._-]", "-", text).strip("-")


def _releasePairs(releases):
    """(newer, older) release pairs, newest first, skipping drafts and releases with no APKs."""
    usable = [r for r in releases if not r.get("draft") and r.get("assets")]
    return list(zip(usable, usable[1:]))


def _apksOf(release):
    found = {}
    for asset in release.get("assets") or []:
        name = str(asset.get("name") or "")
        if not name.lower().endswith(".apk"):
            continue
        abi = _abiOf(name)
        if abi:
            found[abi] = asset
    return found


def _put(url, path, token):
    with open(path, "rb") as f:
        body = f.read()
    req = urllib.request.Request(url, data=body, method="PUT", headers={
        "Authorization": "Bearer " + token,
        "Content-Type": "application/octet-stream",
        "User-Agent": "nvidiator-release",
    })
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read().decode("utf-8") or "{}")


def _existingManifest(base, token):
    try:
        with urllib.request.urlopen(base.rstrip("/") + "/" + MANIFEST, timeout=30) as r:
            data = json.loads(r.read().decode("utf-8"))
        if isinstance(data, dict) and data.get("format") == 1:
            return data
    except urllib.error.HTTPError as e:
        if e.code != 404:
            print("::warning::the patch host answered %d for the manifest; starting a new one" % e.code)
    except Exception as e:
        print("::warning::could not read the existing manifest (%s); starting a new one" % e)
    return {"format": 1, "patches": []}


def publish(repo, gh_token, patch_token, workdir, upload, channel, pairs=1):
    """One channel at a time: its patches and its manifest live under its own path on the host, so a
    stable install can only ever read stable patches. Nothing here writes to another channel."""
    os.makedirs(workdir, exist_ok=True)
    root = upload.rstrip("/") + "/" + channel
    releases = _api("/repos/%s/releases?per_page=20" % repo, gh_token)
    chosen = _releasePairs(releases)[:pairs]
    if not chosen:
        return {"published": [], "reason": "there is no earlier release to patch from"}

    manifest = _existingManifest(root, patch_token)
    entries = [e for e in manifest.get("patches") or [] if isinstance(e, dict)]
    published = []
    for newer, older in chosen:
        new_apks = _apksOf(newer)
        old_apks = _apksOf(older)
        for abi in ABIS:
            if abi not in new_apks or abi not in old_apks:
                continue
            name = "nvidiator-%s-to-%s-%s.patch" % (
                _slug(older["tag_name"].lstrip("v")), _slug(newer["tag_name"].lstrip("v")), _slug(abi))
            if any(e.get("name") == name for e in entries):
                continue
            old_path = _download(old_apks[abi]["browser_download_url"],
                                 os.path.join(workdir, "old-" + _slug(abi) + ".apk"), gh_token)
            new_path = _download(new_apks[abi]["browser_download_url"],
                                 os.path.join(workdir, "new-" + _slug(abi) + ".apk"), gh_token)
            patch_path = os.path.join(workdir, name)
            report = make_patch.make_patch(old_path, new_path, patch_path)
            if not report["worthIt"]:
                print("::notice::%s would be %d bytes for a %d byte APK, so it is not published"
                      % (name, report["bytes"], report["newBytes"]))
                os.remove(patch_path)
                os.remove(old_path)
                os.remove(new_path)
                continue
            answer = _put(root + "/upload/" + name, patch_path, patch_token)
            entries.append({
                "name": name,
                "url": root + "/" + name,
                "abi": abi,
                "base": older["tag_name"].lstrip("v"),
                "result": newer["tag_name"].lstrip("v"),
                "size": report["bytes"],
                "sha256": answer.get("sha256") or make_patch._sha256(patch_path).hex(),
                "resultSha256": report["resultSha256"],
                "resultSize": report["newBytes"],
                "baseBytes": report["oldBytes"],
            })
            published.append(entries[-1])
            os.remove(patch_path)
            os.remove(old_path)
            os.remove(new_path)

    if not published:
        return {"published": [], "reason": "no pair was worth patching"}

    manifest = {"format": 1, "patches": entries}
    manifest_path = os.path.join(workdir, MANIFEST)
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1, sort_keys=True)
        f.write("\n")
    _put(root + "/upload/" + MANIFEST, manifest_path, patch_token)
    return {"published": published, "manifestEntries": len(entries)}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Publish update patches for the newest release.")
    ap.add_argument("--repo", required=True, help="owner/name on GitHub")
    ap.add_argument("--gh-token", required=True, help="GitHub token, to list releases and fetch APKs")
    ap.add_argument("--patch-token", required=True, help="the patch host's upload token")
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--upload", default="https://ttbot.cinovasoft.com/nvidiator-updates")
    ap.add_argument("--channel", required=True, help="stable, rc, beta or dev: the path this release belongs to")
    ap.add_argument("--pairs", type=int, default=1, help="how many release pairs to patch (newest first)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    result = publish(args.repo, args.gh_token, args.patch_token, args.workdir, args.upload,
                     args.channel, args.pairs)
    if args.json:
        print(json.dumps(result))
    else:
        if not result["published"]:
            print("No patches published: %s" % result.get("reason"))
        for entry in result["published"]:
            print("published %s: %d bytes, %s to %s (%s)"
                  % (entry["name"], entry["size"], entry["base"], entry["result"], entry["abi"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
