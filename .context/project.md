## Resume
- Covers: ssvd's mission, scope, tech stack, directory layout, and relationship to ssvs
- Entry points: ssvd-spec.md (authoritative spec, v1.1); ~/ssvs (reference implementation)
- State: full CLI surface implemented — register/update/unregister/list/fetch/current/check, digest cache backing `check`, versions cache backing `list`/`fetch` by default (refreshed by `update`); first target shipped as `examples/llama.cpp.json` + README

## Mission
- ssvd (Simple Software Version Downloader): a lightweight, dependency-free CLI.
- Discovers software versions from any source (GitHub releases, mirrors, arbitrary URLs) via a small config registry.
- Downloads selected versions, verifies sha256 when the source provides one, runs user-defined post-processing.
- Finalizes versions into folders that ssvs (Simple Software Version Switcher) can activate.
- Design principle: the CLI owns the lifecycle; user configs own the source knowledge.

## Scope (v1)
- In: JSON config registry; versions step (fetch + optional transform); download, verify, hooks, atomic finalize; CLI commands register/update/unregister/list/fetch/current/check.
- First target: ggml-org/llama.cpp GitHub releases — shipped as `examples/llama.cpp.json` (tar.gz assets; platform via the `variables.asset` knob). `examples/` also carries `llama.cpp-full.json` and `llama.cpp-unsloth.json`: one pair per asset, versions composed from the release tag plus platform tokens (unique versions are required by dedup + dest layout), tags = os/back-end/arch.
- Out: building from source; model weights (`.gguf`); parallel/resumable downloads and queues; Windows beyond bash via Git-Bash/WSL.

## Tech stack
- Python 3, stdlib only (`urllib.request`/`http.client`, `json`, `hashlib`, `subprocess`, `tempfile`, `argparse`).
- Minimum Python version: 3.12 (project convention, matching ssvs).
- Single package `ssvd/` + `bin/ssvd` bash launcher (ssvs pattern: repo root on `PYTHONPATH`, `exec python3 -m ssvd "$@"`).

## Directory layout
- Repo: `ssvd/` package + `bin/ssvd` launcher, `tests/`, `examples/`, `docs/config.md` (user-facing config reference: schema, built-in variables, authoring guide); README is the quickstart linking it.
- Base: `$SSVD_HOME` if set, else `~/.ssvd`; `SSVD_HOME` redirects everything (tests, alternate installs).
- `configs/<program>.json` — one registry entry per program.
- `programs/<program>/<version>/` — default dest; finalized, complete folders only.
- `dest` is optional per config and overrides the default; any dest may be registered with ssvs.
- All paths in configs undergo `~`-expansion.

## Relationship to ssvs
- ssvs activates version folders; ssvd produces them — dest layouts are ssvs-compatible by construction (version = directory name).
- Workflow: `ssvd register` → `ssvd update` → `ssvd list` → `ssvd fetch` → `ssvs use`; indexes agree because both tools list newest-first in natural order.
- ssvs defaults to shim link mode; registering an ssvd dest needs no special care (either link mode works).
- `~/ssvs` is the reference implementation: conventions and small helpers (natural sort, pager, picker, atomic writes) are copied from it, not redesigned.
- Deferred v2 convenience: `ssvd fetch --use` flips the ssvs exposure after finalizing.