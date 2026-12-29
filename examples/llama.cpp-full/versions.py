"""One pair per binary asset of every release of ggml-org/llama.cpp.

The simplest possible registration: fetch, classify, print pairs. The
version is the release tag plus the asset's distinguishing tokens
(os, back-end, arch) — ssvd requires unique versions — and `tags`
carries the clean [os, back-end, arch] triple for display.

Run it standalone to debug: `python3 versions.py | head`.
"""

import json
import os
import urllib.request

REPO = os.environ.get("LLAMA_CPP_REPO", "ggml-org/llama.cpp")
API = f"https://api.github.com/repos/{REPO}/releases?per_page=100"
TOKEN = os.environ.get("GITHUB_TOKEN")  # optional: raises the rate limit

OS = ("ubuntu", "win", "macos", "android", "linux")
ARCH = ("x64", "arm64", "s390x")
BACKENDS = ("cuda", "rocm", "vulkan", "sycl", "opencl", "openvino",
            "zdnn", "adreno", "snapdragon", "cpu")


def classify(name, tag):
    """(tags, version) for a binary asset name, or None to skip it."""
    stem = name[:-7] if name.endswith(".tar.gz") else name[:-4]
    tokens = stem.split("-")
    os_name = next((t for t in tokens if t in OS), None)
    arch = next((t for t in tokens if t in ARCH), None)
    backend = next((t for t in tokens if t in BACKENDS), None)
    if not (os_name and arch and backend):
        return None
    return [os_name, backend, arch], f"{tag}-{os_name}-{backend}-{arch}"


def fetch():
    request = urllib.request.Request(API, headers={"User-Agent": "ssvd"})
    if TOKEN:
        request.add_header("Authorization", f"Bearer {TOKEN}")
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


for release in fetch():
    tag = release.get("tag_name") or ""
    if not tag:
        continue  # the full config keeps pre-releases — llama.cpp ships
               # every release as one, so drafts are the only ones skipped
    for asset in release.get("assets", []):
        name = asset.get("name", "")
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