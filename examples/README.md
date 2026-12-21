# Example configs

Three working configs for llama.cpp, each a different shape (the full schema
reference is in [docs/config.md](../docs/config.md)):

| Config | Source | Shape |
|---|---|---|
| `llama.cpp.json` | ggml-org/llama.cpp | one asset per release; the platform is a `variables.asset` knob; version = the release tag |
| `llama.cpp-full.json` | ggml-org/llama.cpp | every binary asset; version = release tag + the asset's distinguishing tokens; tags = `[os, back-end, arch]` |
| `llama.cpp-unsloth.json` | unslothai/llama.cpp | every prebuilt (`app-*` + macOS); same composed-version scheme; back-ends keep unsloth's full token (`cuda13-portable`, `rocm-gfx110X`, ...) |

```
ssvd register llama.cpp-full examples/llama.cpp-full.json
ssvd list llama.cpp-full
```

## Why the versions look like `b13526-ubuntu-cuda-12.8-x64`

ssvd requires each version to be unique — versions key the pair list
(duplicates are dropped, first wins) and name the dest folder
(`<dest>/<version>`). So "one pair per asset" can't reuse the bare release
tag: the two full-matrix configs compose the version from the tag plus every
token that tells the asset apart (os, back-end, arch, build numbers like
`cuda-12.8` or `sycl-fp16`). The `tags` field still carries the clean
`[os, back-end, arch]` triple for display.

## Notes

- The full/unsloth configs' root `after` hooks unpack `.tar.gz` with `tar`
  and `.zip` with `unzip` — `unzip` must be installed for Windows assets.
- Draft releases are skipped. The full config keeps pre-releases too —
  llama.cpp ships every release as a pre-release, so skipping them would
  find nothing.
- Both hit the GitHub API unauthenticated: 60 requests/hour per IP. `register`
  and every `list`/`fetch` re-run the versions step, so rapid iteration can
  exhaust the limit (HTTP 403). Authenticate with a `GITHUB_TOKEN` header in
  your own `after` code if you need more.