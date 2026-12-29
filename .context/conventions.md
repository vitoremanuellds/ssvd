## Resume
- Covers: implementation constraints and conventions ssvd follows, mostly mirroring ssvs
- Entry points: ssvd-spec.md §6; ~/ssvs for the proven patterns to copy
- State: constraints fixed by spec v1.2 and project conventions (AGENTS.md); registration is program folders (`ssvd.toml` + `versions.*` + optional `install.*` script)

## Language and packaging
- Python 3.12, stdlib only — no third-party dependencies.
- Single package `ssvd/` + `bin/ssvd` bash launcher: repo root on `PYTHONPATH`, `exec python3 -m ssvd "$@"`.
- Atomic writes everywhere (configs, cache, init artifacts): temp file + `os.replace` — pattern proven in ssvs.

## ssvs conventions to mirror
- Natural-order newest-first lists: index 1 = newest (`b5000` before `b4000`, `v1.10` before `v1.9`); `date` is displayed but never drives ordering.
- Numbered pickers: `q`/EOF cancels with exit 1, nothing changes.
- Terminal paging: auto-page by a fixed default of 10 versions (ENTER next page, `p` previous, `q` stop); numbers stay global across pages. A number selects in the picker; in a plain listing a number cancels.
- `--page-size N`: `0` prints everything, negative rejected; non-TTY prints everything, never prompts.
- Small helpers (natural sort, pager, picker) are copied from ssvs rather than redesigned — consistency between the two CLIs is a feature; the pager's internals have since drifted (decomposed into private helpers, see decisions/0003; in-place page-turn redraw via `Console.erase_block`, decisions/0005, a TTY-only deviation from ssvs's append-style output) while behavior, API, and non-TTY output format still match ssvs.

## Code structure (SOLID)

- One responsibility per module/class; no god classes — keep files small, split as they grow.
- Dedicated IO seam: `ssvd/console.py`'s `Console` owns stdin/stdout/stderr and TTY detection; constructed once in `cli.main()` and injected downward; no other module touches the streams directly.
- Command handlers stay small and separate from parser construction (`cli.py` parses and dispatches only).

## Test style

- Given-When-Then with `# arrange` / `# act` / `# assert` comment-delimited blocks in every test.
- Test method names follow the same format: `test_given_<x>_when_<y>_then_<z>`.
- `unittest`, no pytest; one `tests/test_*.py` per module — package-ized
  modules nest under `tests/test_<pkg>/` with a `support.py` for shared
  scaffolding (not `test_*`, so never collected).
- Hermetic classes needing a redirected `$SSVD_HOME` subclass
  `tests.harness.HomeRedirectTests`: `self.home` (fresh temp dir as `Path`),
  `self.console` (fake streams), `PREFIX` class attribute for the mkdtemp
  namespace; env + tempdir cleaned in tearDown.
- HTTP fixtures come from `tests.harness` too: `start_server(routes)` →
  `(server, base_url)` (localhost, ephemeral port), `stop_server(server)`;
  the handler serves `server.routes` (mutable per request) and counts
  requests in `server.hits`; `_jsonl(pairs)` builds stream bodies.
- Command-level tests register hermetic program folders, not JSON configs:
  `tests/test_commands/support.py::make_folder(home, name, pairs, dest=,
  variables=, env_script=)` builds `ssvd.toml` + a versions script printing
  the pair stream directly (no network needed).

## Environment and networking
- `SSVD_HOME` redirects all paths; `~`-expansion on all config paths.
- `GITHUB_TOKEN` is not the CLI's concern: the environment passes through untouched into the versions script; the user's script authenticates itself (e.g. `os.environ.get("GITHUB_TOKEN")`).
- The versions script owns fetching entirely (stdlib `urllib` in the script): ssvd runs it, reads its stdout pair stream, never its environment writes.

## Testing
- Tests mirror ssvs: one `tests/test_*.py` per module (nested test
  packages for package-ized modules, see Code structure).
- `SSVD_HOME` redirect keeps tests out of the real home.
- A local `http.server` fixture stands in for remote sources.
- Transforms are exercised with real bash/python subprocesses.