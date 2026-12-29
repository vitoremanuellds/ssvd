# Example program folders

Two working program folders for llama.cpp, each a different shape (the full
folder reference is in [docs/config.md](../docs/config.md)):

| Folder | Source | Shape |
|---|---|---|
| `llama.cpp-full/` | ggml-org/llama.cpp | every binary asset; version = release tag + the asset's distinguishing tokens; tags = `[os, back-end, arch]` |
| `llama.cpp-unsloth/` | unslothai/llama.cpp | every prebuilt (`app-*` + macOS); same composed-version scheme; back-ends keep unsloth's full token (`cuda13-portable`, `rocm-gfx110X`, ...) |

```
ssvd register llama.cpp-full examples/llama.cpp-full
ssvd list llama.cpp-full
```

Each folder is `ssvd.toml` + `versions.py` (the GitHub releases API, one
pair per asset) + `install.sh` (unpacks the archive so the version dir holds
its contents).

## Why the versions look like `b13526-ubuntu-cuda-12.8-x64`

ssvd requires each version to be unique — versions key the pair list
(duplicates are dropped, first wins) and name the dest folder
(`<dest>/<version>`). So "one pair per asset" can't reuse the bare release
tag: both folders compose the version from the tag plus every token that
tells the asset apart (os, back-end, arch, build numbers like `cuda-12.8`
or `sycl-fp16`). The `tags` field still carries the clean `[os, back-end,
arch]` triple for display.

## Notes

- The `install.sh` scripts unpack `.tar.gz` with `tar` and `.zip` with
  `unzip` — `unzip` must be installed for Windows assets.
- Draft releases are skipped. The full folder keeps pre-releases too —
  llama.cpp ships every release as a pre-release, so skipping them would
  find nothing.
- Both hit the GitHub API unauthenticated: 60 requests/hour per IP. `ssvd
  update` and every `--refresh` re-run the versions script, so rapid
  iteration can exhaust the limit (HTTP 403). Authenticate with a
  `GITHUB_TOKEN` header in the script if you need more.