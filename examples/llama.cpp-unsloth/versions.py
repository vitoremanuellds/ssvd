"""One pair per prebuilt binary asset of unslothai/llama.cpp.

The whole registration is this script: it fetches the GitHub releases
(itself — no ssvd glue), classifies every `app-*` prebuild and macOS
build, and prints one JSON object per line on stdout:

    {"version": ..., "url": ..., "tags": [...], "date": ..., "sha256": ...}

Versions must be unique (they key the pair list and name the dest
folder), so each version is the release tag plus the platform slug:
`<tag>-<os>-<backend>-<arch>`, e.g.
`b13729-mix-2232914-ubuntu-cuda13-portable-x64`.

Run it standalone to debug: `python3 versions.py | head`.
"""

import json
import os
import urllib.request

REPO = os.environ.get("LLAMA_CPP_REPO", "unslothai/llama.cpp")
API = f"https://api.github.com/repos/{REPO}/releases?per_page=100"
TOKEN = os.environ.get("GITHUB_TOKEN")  # optional: raises the rate limit


def classify(name, tag):
    """(tags, version) for a binary asset name, or None to skip it."""
    if name.startswith("app-"):
        stem = name[4:-7] if name.endswith(".tar.gz") else name[4:-4]
        parts = stem[len(tag) + 1:].split("-")
        os_name, arch, backend = parts[0], parts[1], "-".join(parts[2:])
        return [os_name, backend, arch], f"{tag}-{os_name}-{backend}-{arch}"
    if "-bin-macos-" in name:
        arch = name.split("-bin-macos-")[1].split(".")[0]
        return ["macos", "metal", arch], f"{tag}-macos-metal-{arch}"
    return None


def fetch():
    request = urllib.request.Request(API, headers={"User-Agent": "ssvd"})
    if TOKEN:
        request.add_header("Authorization", f"Bearer {TOKEN}")
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


for release in fetch():
    tag = release.get("tag_name") or ""
    if release.get("prerelease") or release.get("draft"):
        continue
    for asset in release.get("assets", []):
        name = asset.get("name", "")
        # binaries only — skips manifests, checksums, and source artifacts
        if not (name.endswith(".tar.gz") or name.endswith(".zip")):
            continue
        found = classify(name, tag)
        if found is None:
            continue
        tags, version = found
        pair = {
            "version": version,
            "url": asset["browser_download_url"],
            "tags": tags,
            "date": release.get("published_at") or "",
        }
        digest = asset.get("digest") or ""
        if digest.startswith("sha256:"):
            pair["sha256"] = digest[7:]
        print(json.dumps(pair))