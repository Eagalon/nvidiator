#!/usr/bin/env python3
"""Publishes update patches for a release: one diff per ABI, plus the manifest the app reads.

    python3 tools/publish_patches.py --repo Eagalon/nvidiator --gh-token "$GH_TOKEN" \\
        --patch-token "$NVDA_PATCH_TOKEN" --workdir /tmp/patches \\
        --upload https://ttbot.cinovasoft.com/nvidiator-updates

Run by the publish job after the release exists. It takes the newest release and the one before it,
downloads their APKs for each ABI, builds a patch from the older to the newer with
tools/make_patch.py, and attaches each patch and the manifest to the release as assets, with the
workflow's own token. The tracker bot copies them from the release to the patch host, so the url in
each manifest entry is the host's path while the record of what exists is the release.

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
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_patch  # noqa: E402

MANIFEST = "manifest.json"
#: The manifest asset is named for its channel, because one release is one channel and the bot
#: reads the release, not a directory.
def manifestAssetName(channel):
    return "manifest-%s.json" % channel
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
    """(newer, older) release pairs, newest first, skipping drafts and releases with no APKs.

    The order is by creation time, not by the order the API returns: it returned build 9 above
    build 11 here, and pairing on that order built a 54 MB patch from a debug-signed APK instead of
    the 1 MB one from the release-signed build beside it."""
    usable = [r for r in releases if not r.get("draft") and r.get("assets")]
    usable.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)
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


def _uploadAsset(release, name, path, token):
    """Attaches one file to a release. The workflow's own token can do this: contents: write is all
    an asset upload needs, so no second credential exists anywhere in this path."""
    url = str(release.get("upload_url") or "")
    if not url:
        raise RuntimeError("release %s has no upload_url" % release.get("tag_name"))
    url = url.split("{", 1)[0] + "?name=" + urllib.parse.quote(name, safe="")
    with open(path, "rb") as f:
        body = f.read()
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + token,
        "Content-Type": "application/octet-stream",
        "User-Agent": "nvidiator-release",
    })
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read().decode("utf-8") or "{}")


def _existingManifest(releases, newer, token):
    """The entries published before this release, carried forward from the newest release that has a
    manifest asset. The host is not read: the releases are the record, and the bot copies what it
    finds there to the host."""
    for release in releases:
        if release.get("id") == newer.get("id"):
            continue
        for asset in release.get("assets") or []:
            if not str(asset.get("name") or "").startswith("manifest-"):
                continue
            path = os.path.join(tempfile.gettempdir(), "previous-" + MANIFEST)
            try:
                _download(asset["browser_download_url"], path, token)
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
                os.remove(path)
                if isinstance(data, dict) and data.get("format") == 1:
                    print("::notice::carrying forward %d entries from %s"
                          % (len(data.get("patches") or []), release.get("tag_name")))
                    return data
            except Exception as e:
                print("::warning::could not read the manifest on %s (%s)" % (release.get("tag_name"), e))
    return {"format": 1, "patches": []}


INDEX = "index.json"


def _versionOfTag(tag):
    return tag[1:] if str(tag).startswith("v") else str(tag)


def _channelOfVersion(version):
    """The channel a version name belongs to, the same rule tools/check_version.py applies: a dash
    starts the prerelease part, and its first word names the channel."""
    dash = version.find("-")
    if dash < 0:
        return "stable"
    word = version[dash + 1:].split(".")[0].lower()
    if word in ("dev", "nightly"):
        return "dev"
    if word == "beta":
        return "beta"
    return "rc"


def assetUrl(repo, tag, name):
    """Where a person's phone downloads this asset from: the release's own download path.

    Not the mirror. The mirror serves the manifest and the index, which are small; the APKs are
    122 MB and the patches are tens of MB, and copying those through it per build is a lot of
    traffic for something GitHub already serves. It also keeps the check out of api.github.com,
    which is where the sixty-requests-an-hour limit lives: a release download is a different host
    and is not rate limited the same way."""
    return "https://github.com/%s/releases/download/%s/%s" % (repo, tag, name)


def buildIndex(releases, channel, repo):
    """The index the app reads before it asks GitHub anything.

    src/main/python/nvidiator/updateClient.py documents the shape and reads it: every build on this
    channel, newest first, with the APKs it published and the host path each one will live at. It
    exists because the check used to fall straight through to GitHub's unauthenticated API, sixty
    requests an hour per address, and answered "GitHub refused the update check for now" at busy
    moments. A reader with no writer is why that happened.
    """
    builds = []
    for rel in releases:
        if rel.get("draft"):
            continue
        version = _versionOfTag(rel.get("tag_name"))
        if _channelOfVersion(version) != channel:
            continue
        apks = {}
        for asset in rel.get("assets") or []:
            name = str(asset.get("name") or "")
            if not name.endswith(".apk") or "-DEBUG-SIGNED" in name:
                continue
            abi = _abiOf(name)
            if abi not in ABIS:
                continue
            entry = {"url": assetUrl(repo, str(rel.get("tag_name") or ""), name),
                     "size": int(asset.get("size") or 0)}
            digest = str(asset.get("digest") or "")
            if digest.startswith("sha256:"):
                entry["sha256"] = digest[len("sha256:"):]
            apks[abi] = entry
        if not apks:
            continue
        builds.append({
            "version": version,
            "channel": channel,
            "prerelease": bool(rel.get("prerelease")),
            "published": str(rel.get("published_at") or rel.get("created_at") or ""),
            "apks": apks,
        })
    updated = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()
    return {"schema": 1, "updated": updated, "builds": builds}


def publish(repo, gh_token, workdir, url_base, channel, pairs=1):
    """One channel at a time. The patches and the manifest are attached to the release itself, with
    the workflow's own token; the url inside each entry is the host's path, because that is what the
    app downloads, and the bot mirrors what the release holds to that path."""
    os.makedirs(workdir, exist_ok=True)
    root = url_base.rstrip("/") + "/" + channel
    releases = _api("/repos/%s/releases?per_page=20" % repo, gh_token)
    chosen = _releasePairs(releases)[:pairs]
    if not chosen:
        return {"published": [], "reason": "there is no earlier release to patch from"}

    manifest = _existingManifest(releases, chosen[0][0], gh_token)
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
            answer = _uploadAsset(newer, name, patch_path, gh_token)
            entries.append({
                "name": name,
                "url": root + "/" + name,
                "abi": abi,
                "base": older["tag_name"].lstrip("v"),
                "result": newer["tag_name"].lstrip("v"),
                "size": report["bytes"],
                "sha256": str((answer.get("digest") or "").split(":")[-1])
                          or make_patch._sha256(patch_path).hex(),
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
    _uploadAsset(chosen[0][0], manifestAssetName(channel), manifest_path, gh_token)

    # The index the app reads first. Written on every publish, from the releases themselves, so it
    # cannot describe a build that is not there and cannot go stale: the newest release carries it
    # and the bot copies it to the host beside the manifest.
    index = buildIndex(releases, channel, repo)
    index_path = os.path.join(workdir, INDEX)
    with open(index_path, "w", encoding="utf-8") as f:
        json.dump(index, f, indent=1, sort_keys=True)
        f.write("\n")
    _uploadAsset(chosen[0][0], INDEX, index_path, gh_token)
    return {"published": published, "manifestEntries": len(entries),
            "manifest": manifest, "manifestBytes": os.path.getsize(manifest_path),
            "indexBuilds": len(index["builds"]), "indexBytes": os.path.getsize(index_path)}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Publish update patches for the newest release.")
    ap.add_argument("--repo", required=True, help="owner/name on GitHub")
    ap.add_argument("--gh-token", required=True, help="GitHub token, to list releases and fetch APKs")
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--url-base", default="https://ttbot.cinovasoft.com/nvidiator-updates",
                    help="where the app reads the patches: the url in each manifest entry is built from it")
    ap.add_argument("--channel", required=True, help="stable, rc, beta or dev: the path this release belongs to")
    ap.add_argument("--pairs", type=int, default=1, help="how many release pairs to patch (newest first)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    result = publish(args.repo, args.gh_token, args.workdir, args.url_base,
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
