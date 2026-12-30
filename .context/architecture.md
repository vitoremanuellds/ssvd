## Resume
- Covers: ssvd's architecture — CLI surface, program-folder registration, versions-script runner, fetch lifecycle
- Entry points: ssvd-spec.md v1.2 (the specification, current with this wiki); ssvd/console.py for the IO seam
- State: registration on program folders (`ssvd.toml` + `versions.*` script + optional `install.*`); pointer/copy/zip/tar.gz records; direct script runner at every call site; install scripts run in the fetch lifecycle's TMP staging; `list` and `fetch` share the query-filter contract (`ssvd/query.py`)

## Modules

| Module | Role |
|---|---|
| `bin/ssvd` | bash launcher: repo root on `PYTHONPATH`, `exec python3 -m ssvd "$@"` |
| `ssvd/__main__.py` | `python -m ssvd` entry, delegates to `cli.main` |
| `ssvd/cli.py` | builds the argparse parser, dispatches to handlers, maps `SsvdError` → exit 1 |
| `ssvd/commands/` | package: one module per command family (`register`, `update`, `listing`, `fetch`, `check`, `unregister`, `current`) + `common.py` (`resolve_program`, `dest_for`, `seed_cache`, `version_dirs`); `__init__.py` re-exports the seven handlers |
| `ssvd/console.py` | `Console` — sole owner of stdin/stdout/stderr and TTY detection; `progress` writes an in-place stdout line (`write` ends it first) |
| `ssvd/paths.py` | `$SSVD_HOME` (else `~/.ssvd`) rooted paths, `~`-expansion, `.parts`/tmp-root/cache-root/program-dir/`registered/`-root helpers |
| `ssvd/fetch/` | package: `selection.py` (version resolution: name/index, TTY picker or list-and-fail, `--all`/`--force` missing-only) + `lifecycle.py` (per-version run: stage announcements + download progress, streamed download + sha256 while writing, TMP staging, optional install script in TMP, atomic finalize with `--force` swap-aside, best-effort digest recording); `__init__.py` holds the `fetch_program(console, program, source, dest, variables, …)` orchestrator |
| `ssvd/cache/` | package: `digests.py` (per-version digest records, atomic — backs `check`) + `versions.py` (versions stream `versions.jsonl`, strict JSONL — backs `list`/`fetch` by default, plus the age phrase); `__init__.py` re-exports the public API and holds `remove_program` |
| `ssvd/check.py` | re-hashes a stored archive against its recorded digest (chunked sha256) |
| `ssvd/errors.py` | `SsvdError` runtime-error type |
| `ssvd/utils.py` | shared generic helpers (`coalesce`, `failed_detail`, `atomic_write`, `CHUNK_SIZE` + `sha256_file`, `human_bytes`, `best_effort`) |
| `ssvd/pairs.py` | `Pair` model + strict JSONL `parse_pairs` (versions-script output contract) + `natural_key`/`sort_versions` + `safe_version`/`render_pair` |
| `ssvd/pager.py` | line-based pager copied from ssvs (Console-adapted): global numbering, paging, optional selection; on a TTY each page turn erases the previous cycle in place via `Console.erase_block` (items + 4 framing lines), stop paths leave the last page printed — `erase_on_select` also erases a valid selection (the program pickers use it) |
| `ssvd/query.py` | pure query filters shared by `list` and `fetch`: `parse_tag_groups` (OR within a comma group, AND across repeats), `filter_pairs` (case-insensitive tag/version substring matching), `apply_query` (passthrough without a query; a query matching nothing is an error) |
| `ssvd/versions.py` | `run_versions_script(source, program, console, variables)` — the direct runner (script discovery, interpreter by extension, env = environ + manifest variables, one subprocess, `parse_pairs` + first-wins `_dedup`); the sole pair-stream seam |
| `ssvd/registry/` | package: `manifest.py` (`ssvd.toml` via tomllib — `load_manifest`, `validate_manifest`, `validate_program_name`) + `records.py` (`{program, source, mode}` records — `save_record`, `load_record`, `source_dir`, `copy_tree`, `remove_copy`; legacy JSON-config detection) + `archives.py` (zip/tar.gz/.tgz extraction, zip-slip-safe, root-or-single-top-folder normalization) + `storage.py` (`list_programs`, `remove_config` — the config-directory helpers records share); `__init__.py` re-exports the public API |
| `tests/` | unittest suite, one `test_*.py` per module (package-ized modules nest under `tests/test_<pkg>/` with a `support.py`), SSVD_HOME-redirect isolation; `tests/test_commands/support.py` builds hermetic program folders (`make_folder`) |

## CLI commands
| Command | Behavior |
|---|---|
| `register [program] <path>` | path is a program folder or a `.zip`/`.tar.gz`/`.tgz` of one; smoke test runs the folder's versions script once (pairs must parse, be non-empty) before anything is stored; `--copy` copies the folder into `registered/<program>/`, archives always copy, plain folders register as pointers; CLI `program` arg wins over the manifest field; duplicate → error; prints `found N versions`; seeds the versions cache |
| `update [program]` | refresh the versions cache: run the versions script live and rewrite `versions.jsonl`; no argument updates every registered program, attempting each, exit 1 if any failed |
| `unregister <program> [--purge]` | record + cache (+ `registered/` copy in copy mode); pointer source folders are never touched; moved pointers still unregister (default dest for `--purge`); dest untouched without `--purge` |
| `list [program] [--page-size N] [--refresh] [--tag …] [--search …]` | numbered newest-first (natural order), ✓ marks versions in dest; cached stream served offline (age line first); `--refresh` runs the versions script live; bare list → dest-based one-liners, no network (TTY: picker first) |
| `fetch [program] [version] [--all] [--force] [--refresh] [--tag …] [--search …]` | download + verify + finalize with stage lines `fetching <version>: download/verify/finalize` then `fetched <version>`; no program arg → TTY picker over registered programs (cancel exits 0) or non-TTY list-and-exit-1; selection from cache, `--refresh` runs the versions script live first; `--tag`/`--search` filter the stream before selection (shared query contract), so indices/picker/`--all` see only matches |
| `current <program>` | version dirs present in dest, newest-first, dot-prefixed skipped |
| `check <program> <version>` | re-hash `dest/<version>/<archive>` against the recorded digest; never touches the network |

- Exit codes: 0 success, 1 runtime error (`ssvd: <message>` on stderr, dest left clean), 2 usage error.

## Program folder registration format
- **Manifest** `<folder>/ssvd.toml` (tomllib): keys ⊆ {`program`, `dest`, `variables`}; `program` required, `[\w.-]+`, no `..`; `dest` string (expanded at use); `variables` string→string, merged into the versions-script environment; unknown keys → loud error naming the field.
- **Versions script**: fixed names `versions.py`/`versions.js`/`versions.sh`, interpreter by extension (python3/node/bash); the script does everything — fetches whatever it likes, prints the JSONL pair stream on stdout (`version`+`url` required; `tags`, `sha256` bare hex, `date` optional); env passes through + manifest variables; cwd = source folder; non-zero exit or unparseable stream → `SsvdError` with the script's stderr; duplicate versions → first wins with warning.
- **Records** `configs/<program>.json` = `{program, source, mode}`, `mode` ∈ {pointer, copy}; pointer `source` = the user's folder (git checkout is truth; missing folder → loud error naming the path, advising re-registration); copy `source` = `registered/<program>/`.
- **Archives**: manifest at archive root or in the single top-level folder — both accepted; other layouts/suffixes/escaping members (absolute or `..`) → loud error.
- Legacy JSON configs are **not migrated**: `load_record` detects them and tells the user to re-register with the folder path.

## Versions cache
- `$SSVD_HOME/cache/<program>/versions.jsonl` — pair stream as emitted (strict JSONL, emitted order); refreshed by `ssvd update` (hard failure on write) and by `list`/`fetch --refresh` (best-effort seeding); seeded at register; served offline by default; missing/malformed → error advising `ssvd update <program>`.

## Fetch lifecycle
0. Program resolution: an explicit arg resolves via `resolve_program`; a missing arg opens a TTY picker over `list_programs()` (cancel exits 0 silently; non-TTY prints the numbered list then `SsvdError` `pass program for 'fetch' …`; empty registry advises `ssvd register`).
1. Pairs from the versions script (`--refresh`) or the versions cache → `--tag`/`--search` filter the sorted stream (`apply_query`; the cache always stores the unfiltered stream) → selection on the filtered stream: name, 1-based newest-first index, picker (TTY)/list-and-fail (non-TTY), `--all` (missing-only; `--force` adds existing), explicit version.
2. Download streamed to `<dest>/.parts/<version>.part`, sha256 while writing; mismatch/network failure discards the `.part`.
3. The verified `.part` moves into a TMP workspace under `$SSVD_HOME/tmp`; with an install script it lands under its URL basename (last path segment, no query; `<version>.part` when the URL has none).
4. Install: a source-folder `install.{sh,py,js}` (interpreter by extension) runs in TMP — cwd = TMP, env = environment pass-through + manifest `variables` + `PROGRAM`/`VERSION`/`DEST`/`TMP`/`ARCHIVE`/`SSVD_HOME` (`DEST` informational; the script works inside TMP only, dest belongs to finalize). Non-zero exit → `SsvdError` with the script's stderr; the `install` stage line precedes the run.
5. Finalize: TMP becomes `<dest>/<version>` (rename/`shutil.move`) — finalize alone writes dest; `--force` swap-aside renamed dot-prefixed only at finalize, restored untouched on failure.
6. Digest recorded after finalize when the pair carried a sha256: `cache/<program>/<version>.json` = `{version, sha256, archive, url}` — `archive` is the staged name; `check` fails loudly when the script consumed it. Best-effort (write failure warns, never fails the fetch); backs `check`.
7. Failure cleanup: `.part`, TMP, run-created `dest/<version>` removed; pre-existing dest untouched; dot-prefixed entries never listed.

## Fetch output
- Stage lines before each phase (`download`, `verify`, `finalize`), then `fetched <version>`; download progress: TTY in-place throttled 250 ms (percent + `human_bytes` sizes with `Content-Length`, bytes-only without), non-TTY 10% milestone lines; progress never affects selection/finalize/exit codes.

## Cache
- Digest records as above; `unregister` removes `cache/<program>/` with the record.