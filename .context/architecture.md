## Resume
- Covers: ssvd's architecture — CLI surface, registry config schema, versions pipeline, fetch lifecycle
- Entry points: ssvd-spec.md §3–§5; ssvs's cli.py/config.py/versions.py for proven patterns
- State: design settled in spec v1.1; skeleton implemented — CLI surface, paths, IO seam, exit codes; command logic pending

## Modules

| Module | Role |
|---|---|
| `bin/ssvd` | bash launcher: repo root on `PYTHONPATH`, `exec python3 -m ssvd "$@"` |
| `ssvd/__main__.py` | `python -m ssvd` entry, delegates to `cli.main` |
| `ssvd/cli.py` | builds the argparse parser, dispatches to handlers, maps `SsvdError` → exit 1 |
| `ssvd/commands.py` | one small handler per command (stubs until their feature tasks) |
| `ssvd/console.py` | `Console` — sole owner of stdin/stdout/stderr and TTY detection |
| `ssvd/paths.py` | `$SSVD_HOME` (else `~/.ssvd`) rooted paths, `~`-expansion |
| `ssvd/errors.py` | `SsvdError` runtime-error type |
| `tests/` | unittest suite, one `test_*.py` per module, SSVD_HOME-redirect isolation |

## CLI commands
| Command | Behavior |
|---|---|
| `register <program> <config.json>` | validate schema, store config, smoke-test source once, print `found N versions` |
| `unregister <program> [--purge]` | config only by default (downloads are the user's); `--purge` also deletes dest; never deletes silently |
| `list [program] [--page-size N]` | numbered, newest-first; ✓ marks versions in dest; no program → one-liners (name + count + newest) |
| `fetch <program> [version] [--all] [--force]` | download + verify + hooks + finalize |
| `current <program>` | version dirs present in dest |
| `check <program> <version>` | recompute sha256 of stored archive metadata; report ok/mismatch |

- Exit codes: 0 success, 1 runtime error (`ssvd: <message>` on stderr, dest left clean), 2 usage error (argparse default).
- `fetch` version arg: a name or a 1-based index from `list` (newest-first, index 1 = newest).
- `fetch` with no version: interactive numbered picker on a TTY (`q`/EOF cancels, exit 1, nothing changes); non-TTY prints the list and exits 1.
- `--all` selects every pair whose folder is missing in dest; `--force` re-downloads existing ones.

## Registry config schema (`$SSVD_HOME/configs/<program>.json`)
- `program` (required): `[\w.-]+`, no `..` — config filename and ssvs program name.
- `versions` (required): the versions-step object.
- `dest` (optional): folder receiving finalized version dirs.
- `before`/`after` (optional): root-level bash hook lists around download.
- `variables` (optional): map merged into the versions-step environment; usable in `url` templates.

## Versions step
- Fields: `use` (bash default | python | js), `before`, `url`, `after`.
- Modes: url only → source already returns normalized pairs; url + after → fetch then transform; after only → transform-only (offline/scripted); neither → invalid, `register` rejects.
- Flow: `before` commands (exported vars feed url templating) → `url` templated with `{VAR}` from `variables`, before-vars, built-ins (`{program}`, `{dest}`) → fetch (GET, follow redirects, `GITHUB_TOKEN` bearer on api.github.com) → `after`.
- `after` input: body on stdin, plus env `RESULT` (may truncate; warn above 100 KiB) and `RESULT_FILE` (full body path).
- `after` output: normalized pairs on stdout, one JSON object per line — `version` + `url` required; `tags`, `sha256` (bare hex), `date` optional; extra fields ignored.
- Interpreter contract: bash stdout is the result; python/js read stdin or `RESULT_FILE` and print pairs; exit 0 = success, non-zero aborts with the stage's stderr shown.

## Fetch lifecycle
1. Versions step → normalized pairs; select by name, index, picker, `--all`, or `--force`.
2. Download to `<dest>/.parts/<version>.part` (create `.parts` as needed).
3. Verify `sha256` when the pair provides one (stream-hash the `.part`; mismatch = hard failure, file discarded).
4. Root `before` (bash).
5. Create temp dir `TMP`; run root `after` sequentially; fail-fast, temp discarded on any non-zero exit.
6. Finalize: if `after` produced `<dest>/<version>`, done; otherwise move `TMP` contents into `<dest>/<version>` via `os.replace`/rename semantics (atomic on same filesystem; `.parts` and temp on `$SSVD_HOME`).
7. `dest/<version>` exists only when fully complete — ssvs may list it.

## Root hook environment
- Env: `PROGRAM`, `VERSION`, `TAG`, `ARCHIVE`, `DEST`, `TMP`, `SSVD_HOME`.
- Placeholders `{archive}`, `{dest}`, `{version}`, `{program}`, `{tmp}` are substituted into hook command strings before execution.

## Cache
- v1 may store digests alongside fetch results in `$SSVD_HOME/cache/<program>/<version>.json` to make `check` possible.