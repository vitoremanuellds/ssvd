## Resume
- Covers: ssvd's mission, scope, tech stack, directory layout, and relationship to ssvs
- Entry points: ssvd-spec.md (authoritative spec, v1.2); ~/ssvs (reference implementation)
- State: full CLI surface implemented — register/update/unregister/list/fetch/current/check on program folders (`ssvd.toml` + versions script + optional install script), digest cache backing `check`, versions cache backing `list`/`fetch` by default (refreshed by `update`); first targets shipped as the `examples/llama.cpp-full` and `examples/llama.cpp-unsloth` folders + README

## Mission
- ssvd (Simple Software Version Downloader): a lightweight, dependency-free CLI.
- Discovers software versions from any source (GitHub releases, mirrors, arbitrary URLs) via registered program folders.
- Downloads selected versions, verifies sha256 when the source provides one, runs the folder's optional install script in a temp workspace.
- Finalizes versions into folders that ssvs (Simple Software Version Switcher) can activate.
- Design principle: the CLI owns the lifecycle; the program folder owns the source knowledge.

## Scope (v1)
- In: program-folder registry (pointer/copy records; zip/tar.gz archives); versions script (fetch anything, print the pair stream); download, verify, optional install script, atomic finalize; CLI commands register/update/unregister/list/fetch/current/check.
- First target: ggml-org/llama.cpp GitHub releases — shipped as the `examples/llama.cpp-full` and `examples/llama.cpp-unsloth` folders: one pair per asset, versions composed from the release tag plus platform tokens (unique versions are required by dedup + dest layout), tags = os/back-end/arch; `install.sh` unpacks each archive into the version dir.
- Out: building from source; model weights (`.gguf`); parallel/resumable downloads and queues; Windows beyond bash via Git-Bash/WSL.

## Tech stack
- Python 3.12, stdlib only (`tomllib`, `urllib.request`/`http.client`, `json`, `hashlib`, `subprocess`, `tempfile`, `argparse`, `zipfile`/`tarfile`).
- Minimum Python version: 3.12 (project convention, matching ssvs).
- Single package `ssvd/` + `bin/ssvd` bash launcher (ssvs pattern: repo root on `PYTHONPATH`, `exec python3 -m ssvd "$@"`).

## Directory layout
- Repo: `ssvd/` package + `bin/ssvd` launcher, `tests/`, `examples/` (program folders), `docs/config.md` (user-facing folder reference: manifest, script contracts, authoring guide); README is the quickstart linking it.
- Base: `$SSVD_HOME` if set, else `~/.ssvd`; `SSVD_HOME` redirects everything (tests, alternate installs).
- `configs/<program>.json` — one registration record per program (`{program, source, mode}`).
- `registered/<program>/` — copy-mode sources (copied folders, extracted archives).
- `programs/<program>/<version>/` — default dest; finalized, complete folders only.
- `dest` is optional per manifest and overrides the default; any dest may be registered with ssvs.
- Manifest-supplied paths undergo `~`-expansion.

## Relationship to ssvs
- ssvs activates version folders; ssvd produces them — dest layouts are ssvs-compatible by construction (version = directory name).
- Workflow: `ssvd register` → `ssvd update` → `ssvd list` → `ssvd fetch` → `ssvs use`; indexes agree because both tools list newest-first in natural order.
- ssvs defaults to shim link mode; registering an ssvd dest needs no special care (either link mode works).
- `~/ssvs` is the reference implementation: conventions and small helpers (natural sort, pager, picker, atomic writes) are copied from it, not redesigned.
- Deferred v2 convenience: `ssvd fetch --use` flips the ssvs exposure after finalizing.