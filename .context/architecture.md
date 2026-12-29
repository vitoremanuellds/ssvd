## Resume
- Covers: ssvd's architecture — CLI surface, registry config schema, versions pipeline, fetch lifecycle
- Entry points: ssvd-spec.md §3–§5; ssvs's cli.py/config.py/versions.py for proven patterns
- State: design settled in spec v1.2; all seven CLI commands implemented (register/update/unregister/list/fetch/current/check); digest cache backs `check`, versions cache backs `list`/`fetch` by default and is refreshed by `update`; fetch prints per-stage progress lines

## Modules

| Module | Role |
|---|---|
| `bin/ssvd` | bash launcher: repo root on `PYTHONPATH`, `exec python3 -m ssvd "$@"` |
| `ssvd/__main__.py` | `python -m ssvd` entry, delegates to `cli.main` |
| `ssvd/cli.py` | builds the argparse parser, dispatches to handlers, maps `SsvdError` → exit 1 |
| `ssvd/commands/` | package: one module per command family (`register`, `update`, `listing`, `fetch`, `check`, `unregister`, `current`) + `common.py` (shared helpers: `read_config`, `seed_cache`, `dest_for`, `version_dirs`); `__init__.py` re-exports the seven handlers |
| `ssvd/console.py` | `Console` — sole owner of stdin/stdout/stderr and TTY detection; `progress` writes an in-place stdout line (`write` ends it first) |
| `ssvd/paths.py` | `$SSVD_HOME` (else `~/.ssvd`) rooted paths, `~`-expansion, `.parts`/tmp-root/cache-root/program-dir helpers |
| `ssvd/fetch/` | package: `selection.py` (version resolution: name/index, TTY picker or list-and-fail, `--all`/`--force` missing-only) + `lifecycle.py` (per-version run: stage announcements + download progress, streamed download + sha256 while writing, root hooks, atomic finalize with `--force` swap-aside, best-effort digest recording); `__init__.py` holds the `fetch_program` orchestrator and re-exports it |
| `ssvd/cache/` | package: `digests.py` (per-version digest records `{version, sha256, archive, url}`, atomic writes — backs `check`) + `versions.py` (versions stream `versions.jsonl`, strict JSONL — backs `list`/`fetch` by default, plus the age phrase); `__init__.py` re-exports the public API and holds `remove_program` (unregister housekeeping) |
| `ssvd/check.py` | re-hashes a stored archive against its recorded digest (chunked sha256); refuses loudly on any gap |
| `ssvd/errors.py` | `SsvdError` runtime-error type |
| `ssvd/utils.py` | shared generic helpers (`coalesce`, `failed_detail`, `atomic_write`, `CHUNK_SIZE` + `sha256_file`, `human_bytes`, `best_effort`) — domain-agnostic; no domain types, no Console import (`best_effort` takes a duck-typed console) |
| `ssvd/pairs.py` | `Pair` model + strict JSONL `parse_pairs` (versions-step output contract) + `natural_key`/`sort_versions` (newest-first ordering) + `safe_version`/`render_pair` (domain helpers: path-safety rule, display line) |
| `ssvd/glue/` | package: `bash.py` / `python.py` / `js.py` mirroring the `use` values (glue template + URL-only tail each); `__init__.py` holds the `_ASSEMBLIES` table, the table-driven `assemble` (before + glue + after into one script per interpreter), and `RESULT_LIMIT` |
| `ssvd/pager.py` | line-based pager copied from ssvs (Console-adapted): global numbering, paging, optional selection |
| `ssvd/scripts.py` | runs the assembled script once in a subprocess (temp work dir, fail-fast) |
| `ssvd/versions.py` | orchestrator: env assembly, dedup, `run_versions_step` (versions-block validation shared with registry) |
| `ssvd/registry/` | package: `validation.py` (spec §3 schema checks — `validate_config`, `validate_versions_step`, `USE_VALUES`) + `storage.py` (atomic config storage + shared JSON-object reader — `save_config`, `load_config`, `read_json_object`, `remove_config`, `list_programs`); `__init__.py` re-exports the public API so all imports keep working |
| `tests/` | unittest suite, one `test_*.py` per module (package-ized modules nest under `tests/test_<pkg>/` with a `support.py`), SSVD_HOME-redirect isolation |

## CLI commands
| Command | Behavior |
|---|---|
| `register [program] <config.json>` | validate schema, smoke-test source once, then store (all-or-nothing); print `found N versions`; already-registered → error; CLI `program` arg wins over the config's field; seeds the versions cache |
| `update [program]` | refresh the versions cache: run the versions step live and rewrite `versions.jsonl`; no argument updates every registered program, attempting each and exiting 1 if any failed; prints `updated <program>: N versions` |
| `unregister <program> [--purge]` | config only by default (downloads are the user's) plus the program's cache dir; `--purge` also deletes dest; reports every removal |
| `list [program] [--page-size N] [--refresh]` | numbered, newest-first (natural order); ✓ marks versions in dest; serves the cached stream with no network (age line first; missing/malformed → exit 1 advising `ssvd update`); `--refresh` runs the versions step live and refreshes the cache (ignored without a program); no program → dest-based one-liners (name + count + newest), no network |
| `fetch <program> [version] [--all] [--force] [--refresh]` | download + verify + hooks + finalize, printing a stage line per phase (`fetching <version>: download/verify/hooks/before/hooks/after/finalize`) plus download progress, then `fetched <version>`; resolves from the cached versions stream (missing/malformed → exit 1 advising `ssvd update`); `--refresh` runs the versions step live and refreshes the cache first |
| `current <program>` | version dirs present in dest, newest-first natural order, one per line; dot-prefixed entries skipped; empty dest → nothing, exit 0 |
| `check <program> <version>` | re-hash `dest/<version>/<archive>` against the digest recorded at fetch; `ok <version>` exit 0, mismatch exit 1; never touches the network |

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
- `load_config` fails loudly on missing/malformed; `remove_config` deletes the file (loud on missing); `list_programs` returns sorted stems of `*.json`.
- All paths honour `SSVD_HOME`.

## Versions step
- Fields: `use` (bash default | python | js), `before`, `url` (strict list), `after`.
- Modes: url only → source already returns normalized pairs; url + after → fetch then transform; after only → transform-only (offline/scripted); neither → invalid, `register` rejects.
- One process: CLI concatenates before + fetch glue + after into one temp script in the `use` interpreter and runs it once — variables stay in scope; no env-diff enumeration.
- Flow: `before` (vars feed url templating) → each `url` fetched (GET, follow redirects, 60s timeout; env passes through untouched — the user's script handles auth like `GITHUB_TOKEN`) → `after`.
- `{VAR}` resolution by direct name lookup in the script (bash `${!name}`, python `globals()`, js `eval`), fallback `variables` map, then built-ins (`{program}`, `{dest}`); before-vars win on conflict; unresolved → error.
- `SSVD_VARIABLES` is assembled from the config's root `variables` map (the schema-legal home); step-level `variables` entries, if present, override on merge.
- Fetch bodies: files `RESULT_FILE_1..N` in the work dir + `RESULT_COUNT`; `RESULT`/`RESULT_FILE` = first body, set only when ≤100 KiB (else unset + stderr warning). stdin is never used for bodies.
- Output: normalized pairs on stdout, one JSON object per line — `version` + `url` required; `tags`, `sha256` (bare hex), `date` optional; extra fields ignored.
- Dedup: pairs form one stream in url order; same `version` → first occurrence wins, later duplicates dropped with a per-pair stderr warning; differing fields on dropped duplicates ignored.
- Fail-fast: the assembled script is parse-checked against its `use` interpreter first (`bash -n` / `python compile()` / `node --check`) — a mismatched `use` errors before any fetch runs; any non-zero script exit then aborts with the script's stderr in `SsvdError`; no partial pair streams.

## Fetch lifecycle
1. Cached versions stream (or, with `--refresh`, the live versions step, which refreshes the cache first) → normalized pairs; select by name, 1-based newest-first index, picker (TTY) / list-and-fail (non-TTY), `--all` (missing-only; `--force` adds existing), or explicit version — existing without `--force` is an error.
2. Download streamed to `<dest>/.parts/<version>.part` (create `.parts` as needed), sha256 hashed while writing; mismatch or network failure discards the `.part`.
3. Create temp dir `TMP` under `$SSVD_HOME/tmp`; the verified `.part` moves into `TMP` before hooks — the artifact is always in TMP and `{archive}` points at it.
4. Root `before` then `after`, one command string at a time via `bash -c` in TMP, fail-fast; output captured, stderr surfaced on failure.
5. Finalize: if `after` produced `<dest>/<version>`, keep it; otherwise `TMP` becomes `<dest>/<version>` (rename; `shutil.move` cross-device). `--force` swap-aside: the old dir is renamed aside (dot-prefixed) only at finalize and restored untouched on any failure.
6. Record the verified digest: after a successful finalize, `cache/<program>/<version>.json` holds `{version, sha256, archive, url}` when the pair carried a sha256 — best-effort: a write failure warns on stderr, never fails the fetch.
7. Failure cleanup: `.part`, `TMP`, and any run-created `dest/<version>` removed; pre-existing dest untouched. `dest/<version>` exists only when fully complete — ssvs may list it.
8. Dot-prefixed dest entries (`.parts`, swap-aside dirs) never appear in `list`/`current` listings.

## Fetch output
- Stage lines print before each phase: `fetching <version>: download`, `: verify`, `: hooks/before`, `: hooks/after`, `: finalize`, then `fetched <version>`; a failure visibly names the phase that failed.
- Download progress: with `Content-Length`, TTY updates the download line in place (throttled to 250 ms; `N% (got / total)` via `human_bytes`), non-TTY prints one line per completed 10% milestone; without a known size, TTY shows bytes-only in place, non-TTY nothing intermediate.
- Progress is informational only: selection, hooks, finalize, digest recording, and exit codes are unaffected; digest recording prints nothing.

## Root hook environment
- Env: `PROGRAM`, `VERSION`, `TAG`, `ARCHIVE`, `DEST`, `TMP`, `SSVD_HOME`.
- Placeholders `{archive}`, `{dest}`, `{version}`, `{program}`, `{tmp}` are substituted into hook command strings before execution.

## Cache
- Digest records: `$SSVD_HOME/cache/<program>/<version>.json` — `{version, sha256, archive, url}`; `archive` is the artifact's file name inside the version dir (`<version>.part`).
- Versions cache: `$SSVD_HOME/cache/<program>/versions.jsonl` — the pair stream as emitted by the versions step (strict JSONL, emitted order); refreshed by `ssvd update` (hard failure on write) and by `list`/`fetch --refresh` (best-effort seeding, warning only), seeded at register; served by `list`/`fetch` by default (no network, no TTL); a missing or malformed cache errors advising `ssvd update <program>`.
- Written by fetch after a successful finalize, only when the pair carried a sha256; atomic (temp + `os.replace`); a `--force` re-fetch overwrites; a write failure warns on stderr and never fails the fetch.
- `check` re-reads the record and re-hashes `dest/<version>/<archive>` in 64 KiB chunks; no record → refusal advising re-fetch — no live fallback, so `check` never touches the network or user code.
- `unregister` removes `cache/<program>/` along with the config (ssvd-owned housekeeping metadata).