## Resume
- Covers: ssvd's architecture — CLI surface, registry config schema, versions pipeline, fetch lifecycle
- Entry points: ssvd-spec.md §3–§5; ssvs's cli.py/config.py/versions.py for proven patterns
- State: design settled in spec v1.2; skeleton, versions pipeline, registry (`register`), and `list` implemented; `unregister`/`fetch`/`current`/`check` pending

## Modules

| Module | Role |
|---|---|
| `bin/ssvd` | bash launcher: repo root on `PYTHONPATH`, `exec python3 -m ssvd "$@"` |
| `ssvd/__main__.py` | `python -m ssvd` entry, delegates to `cli.main` |
| `ssvd/cli.py` | builds the argparse parser, dispatches to handlers, maps `SsvdError` → exit 1 |
| `ssvd/commands.py` | one small handler per command (`register` + `list` implemented; `unregister`/`fetch`/`current`/`check` stubs) |
| `ssvd/console.py` | `Console` — sole owner of stdin/stdout/stderr and TTY detection |
| `ssvd/paths.py` | `$SSVD_HOME` (else `~/.ssvd`) rooted paths, `~`-expansion |
| `ssvd/errors.py` | `SsvdError` runtime-error type |
| `ssvd/pairs.py` | `Pair` model + strict JSONL `parse_pairs` (versions-step output contract) + `natural_key`/`sort_versions` (newest-first ordering) |
| `ssvd/glue.py` | assembles before + fetch glue + after into one script per interpreter (`use`) |
| `ssvd/pager.py` | line-based pager copied from ssvs (Console-adapted): global numbering, paging, optional selection |
| `ssvd/scripts.py` | runs the assembled script once in a subprocess (temp work dir, fail-fast) |
| `ssvd/versions.py` | orchestrator: config validation, env assembly, dedup, `run_versions_step` |
| `ssvd/registry.py` | registry schema validation + atomic config storage (`validate_config`, `save_config`, `load_config`, `list_programs`) |
| `tests/` | unittest suite, one `test_*.py` per module, SSVD_HOME-redirect isolation |

## CLI commands
| Command | Behavior |
|---|---|
| `register [program] <config.json>` | validate schema, smoke-test source once, then store (all-or-nothing); print `found N versions`; already-registered → error; CLI `program` arg wins over the config's field |
| `unregister <program> [--purge]` | config only by default (downloads are the user's); `--purge` also deletes dest; never deletes silently |
| `list [program] [--page-size N]` | numbered, newest-first (natural order); ✓ marks versions in dest; source-backed via the versions step; no program → dest-based one-liners (name + count + newest), no network |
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

## Registry validation and storage
- `validate_config`: top-level keys ⊆ {program, versions, dest, before, after, variables}; unknown keys rejected; first violation raises `SsvdError` with the field path.
- `program` matches `[\w.-]+`, no `..`; `versions` object with keys ⊆ {use, before, url, after}; `use` ∈ {bash, python, js} default bash; `url` strict list of non-empty strings (bare string invalid); at least one of url/after; `dest` string; root `before`/`after` string lists; `variables` string→string map.
- Storage: one JSON file per program at `configs/<program>.json`; atomic (temp file in configs dir + `os.replace`, fsync, temp removed on failure); `configs/` created as needed.
- `load_config` fails loudly on missing/malformed; `list_programs` returns sorted stems of `*.json`.
- All paths honour `SSVD_HOME`.

## Versions step
- Fields: `use` (bash default | python | js), `before`, `url` (strict list), `after`.
- Modes: url only → source already returns normalized pairs; url + after → fetch then transform; after only → transform-only (offline/scripted); neither → invalid, `register` rejects.
- One process: CLI concatenates before + fetch glue + after into one temp script in the `use` interpreter and runs it once — variables stay in scope; no env-diff enumeration.
- Flow: `before` (vars feed url templating) → each `url` fetched (GET, follow redirects, 60s timeout; env passes through untouched — the user's script handles auth like `GITHUB_TOKEN`) → `after`.
- `{VAR}` resolution by direct name lookup in the script (bash `${!name}`, python `globals()`, js `eval`), fallback `variables` map, then built-ins (`{program}`, `{dest}`); before-vars win on conflict; unresolved → error.
- Fetch bodies: files `RESULT_FILE_1..N` in the work dir + `RESULT_COUNT`; `RESULT`/`RESULT_FILE` = first body, set only when ≤100 KiB (else unset + stderr warning). stdin is never used for bodies.
- Output: normalized pairs on stdout, one JSON object per line — `version` + `url` required; `tags`, `sha256` (bare hex), `date` optional; extra fields ignored.
- Dedup: pairs form one stream in url order; same `version` → first occurrence wins, later duplicates dropped with a per-pair stderr warning; differing fields on dropped duplicates ignored.
- Fail-fast: any non-zero script exit aborts with the script's stderr in `SsvdError`; no partial pair streams.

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