## Resume
- Covers: implementation constraints and conventions ssvd follows, mostly mirroring ssvs
- Entry points: ssvd-spec.md §6; ~/ssvs for the proven patterns to copy
- State: constraints fixed by spec v1.1; no code yet

## Language and packaging
- Python 3, stdlib only — no third-party dependencies.
- Single package `ssvd/` + `bin/ssvd` bash launcher: repo root on `PYTHONPATH`, `exec python3 -m ssvd "$@"`.
- Atomic writes everywhere (configs, cache, init artifacts): temp file + `os.replace` — pattern proven in ssvs.

## ssvs conventions to mirror
- Natural-order newest-first lists: index 1 = newest (`b5000` before `b4000`, `v1.10` before `v1.9`); `date` is displayed but never drives ordering.
- Numbered pickers: `q`/EOF cancels with exit 1, nothing changes.
- Terminal paging: auto-page by terminal height (ENTER next page, `p` previous, `q` stop); numbers stay global across pages.
- `--page-size N`: `0` prints everything, negative rejected; non-TTY prints everything, never prompts.
- Small helpers (natural sort, pager, picker) are copied from ssvs rather than redesigned — consistency between the two CLIs is a feature; v1 decision, revisit if they drift.

## Environment and networking
- `SSVD_HOME` redirects all paths; `~`-expansion on all config paths.
- `GITHUB_TOKEN` honored as bearer token on api.github.com requests (rate limits).
- `RESULT` size guard: warn above 100 KiB and rely on `RESULT_FILE` (env vars bounded ~128 KiB on Linux).

## Testing
- Tests mirror ssvs: one `tests/test_*.py` per module.
- `SSVD_HOME` redirect keeps tests out of the real home.
- A local `http.server` fixture stands in for remote sources.
- Transforms are exercised with real bash/python subprocesses.