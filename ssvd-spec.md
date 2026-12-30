# Specification: `ssvd`

**Version:** 1.2 · **Date:** 2026-12-29 · **Companion tool:** `ssvs` (Simple Software Version Switcher)

> v1.2: registration redesigned onto **program folders** — `ssvd.toml`
> manifest plus real versions/install scripts replace the JSON config, its
> assembled versions step, and the root `before`/`after` hooks. Archives
> (zip/tar.gz) register like folders; records gain a pointer/copy mode.

A lightweight, dependency-free CLI that discovers software versions from any
source (GitHub releases, mirrors, arbitrary URLs) via registered **program
folders**, downloads selected versions, verifies them, runs an optional
user install script, and finalizes them into folders that `ssvs` can
activate.

Design principle: **the CLI owns the lifecycle; the program folder owns the
source knowledge.** Every source is reduced to the same normalized output —
JSON lines of version pairs — by one versions script per program.

---

## 1. Purpose & Scope

Build a CLI (`ssvd` — Simple Software Version Downloader) that:

- Registers software definitions as **program folders** (a directory holding
  an `ssvd.toml` manifest and version/install scripts), by pointer or by
  copy/extract — a folder, or a `.zip`/`.tar.gz`/`.tgz` archive of one.
- Lists available versions by running the folder's *versions script*
  (python/js/bash — it fetches whatever it likes and prints the pair stream).
- Downloads a chosen version (or all missing versions), verifies `sha256` when
  the source provides one, runs the folder's optional *install script* in a
  temp workspace, and moves the finished folder atomically into `dest`.
- Produces `dest` layouts directly consumable by `ssvs` (version = directory
  name under `dest`).

**First target:** `ggml-org/llama.cpp` GitHub releases (tags like `b5123`,
asset `llama-<tag>-bin-<os>-<arch>-<backend>.zip`, digests available since
mid-2025).

**Out of scope for v1:**

- Building from source.
- Model weights (`.gguf`) management.
- Parallel downloads, resumable downloads, download queues.
- Migration from the old JSON configs — re-register by hand (v1.1 format is
  gone; `unregister`-style detection tells the user to re-register).
- Windows support beyond "bash via Git-Bash/WSL" (scripts assume POSIX).

---

## 2. Directory Layout

Base directory: `$SSVD_HOME` if set, else `~/.ssvd`.

```
$SSVD_HOME/
├── configs/
│   └── <program>.json        # registration record (see 3.3)
├── registered/
│   └── <program>/            # copy-mode sources (copied folders, extracted archives)
├── programs/
│   └── <program>/            # default dest; version folders live here
│       └── <version>/        # finalized, complete folders only
├── cache/
│   └── <program>/            # versions.jsonl + per-version digest records
└── tmp/                      # scratch space for in-flight fetches
```

`dest` per manifest is optional and overrides the default
`$SSVD_HOME/programs/<program>`. Any `dest` may be registered with `ssvs`;
then `ssvd fetch` + `ssvs use` is the full workflow.

Environment contract: `SSVD_HOME` redirects everything (tests, alternate
installs). `~`-expansion applies to manifest-supplied paths.

---

## 3. Program Folders

### 3.1 The manifest

`<folder>/ssvd.toml`, parsed with stdlib `tomllib`:

```toml
program = "llama.cpp"
dest = "~/dl/llama.cpp"          # optional

[variables]
REPO = "ggml-org/llama.cpp"      # optional
```

| Key | Required | Description |
|---|---|---|
| `program` | yes | Program name. Validated: `[\w.-]+`, no `..`. Used as record filename and ssvs program name. |
| `dest` | no | Folder receiving finalized version dirs (expanded at use). Default: `$SSVD_HOME/programs/<program>`. |
| `variables` | no | String→string map, merged into the versions-script environment. |

Unknown keys are rejected with an error naming the field. Everything else in
the folder is ignored by ssvd.

### 3.2 The scripts

**Versions script** — fixed names `versions.py` / `versions.js` /
`versions.sh`, interpreter by extension (`python3` / `node` / `bash`). The
script does everything: fetches whatever it likes and prints **normalized
pairs** to stdout, one JSON object per line:

```json
{"version": "b5123", "url": "https://...zip", "tags": ["cuda"], "sha256": "2151b6...", "date": "2025-06-03T12:00:00Z"}
```

`version` and `url` required; `tags`, `sha256` (bare hex, no `sha256:`
prefix), `date` optional. Extra fields are ignored.

- Run once per invocation; cwd = the folder; environment passes through
  untouched plus the manifest `variables`. Authenticated sources (e.g. GitHub
  API rate limits) are the script's job: it inherits the CLI environment as-is
  (including `GITHUB_TOKEN`) and reads it itself.
- Non-zero exit or an unparseable stdout fails the run loudly with the
  script's stderr — no partial results.
- Duplicate versions: the **first occurrence wins**, later ones are dropped
  with a warning.

**Install script** — optional, fixed names `install.sh` / `install.py` /
`install.js`, same interpreter mapping. Runs in the fetch lifecycle's temp
workspace after the verified archive is staged (section 4); env in 4.1. It
works **inside `$TMP` only** — unpacking, rearranging, enriching. `dest`
belongs to the CLI alone.

### 3.3 Registration records

`ssvd register [program] <path>`:

- `<path>` a folder → a **pointer** record: the folder stays the source of
  truth (edit it in place; `ssvd update` picks changes up without
  re-registering).
- `<path>` a `.zip`/`.tar.gz`/`.tgz` archive, or `--copy` on a folder → a
  **copy**: the tree lands under `$SSVD_HOME/registered/<program>/`
  (archives extracted zip-slip-safe — members escaping the destination are
  rejected; the manifest must sit at the archive root or in a single
  top-level folder).

The record is `$SSVD_HOME/configs/<program>.json`:

```json
{"program": "llama.cpp", "source": "/home/me/src/llama.cpp", "mode": "pointer"}
```

`mode` ∈ {`pointer`, `copy`}. A pointer whose folder is missing fails loudly
on any command, naming the path and advising re-registration. A leftover
v1.1 JSON config is detected and answered with the same advice.

**Smoke test**: registration runs the folder's versions script once — the
pairs must parse and be non-empty before anything is stored (all-or-nothing).
The CLI `program` argument wins over the manifest field; duplicates are an
error. Success prints `found N versions`.

---

## 4. Download & Finalization Lifecycle

`ssvd fetch [program] [version] [--tag G] [--search S]`:

0. With no program arg: a TTY opens a numbered picker over the registered
   programs (cancel exits 0 silently; a selection erases the program list
   in place); non-TTY prints the numbered program
   list and fails with `pass program for 'fetch'` (same contract as the
   version picker below). Nothing registered is an error advising
   `ssvd register`.
1. Pairs from the versions cache (`ssvd update`/register keep it current) or,
   with `--refresh`, from a live versions-script run. `--tag`/`--search`
   filter the stream (same contract as `list`) before selection — the
   picker, the 1-based index, and `--all` all see only the matches; a
   query matching nothing is an error. Version selection
   mirrors ssvs conventions: a version *name*, or a 1-based *index* from
   `list` (newest-first, index 1 = newest). With no version arg: an
   interactive numbered picker on a TTY (`q`/EOF cancels, nothing changes,
   exit 1); on non-TTY, print the list and exit 1. `--all` selects every
   pair whose folder is missing in `dest`; `--force` adds the existing ones.
2. Download to `<dest>/.parts/<version>.part` (create `.parts` as needed),
   streaming, hashing `sha256` while writing.
3. Verify the digest when the pair provides one (mismatch = hard failure,
   the `.part` is discarded).
4. Stage: the verified archive moves into a fresh temp workspace `TMP` under
   `$SSVD_HOME/tmp` (same filesystem as dest), named by the URL's basename
   (`<version>.part` when the URL has none) so scripts can switch on its
   extension.
5. Install: when the folder carries an install script, it runs in `TMP` with
   env per 4.1. Fail-fast: non-zero exit aborts with the script's stderr;
   the `.part`, `TMP`, and any partial `dest/<version>` are removed — dest
   stays clean.
6. Finalize: `TMP` becomes `<dest>/<version>` via `os.rename`/move semantics
   (atomic on the same filesystem; cross-device falls back to `shutil.move`).
   With `--force` over an existing dir, the old dir is swapped aside only at
   finalize and restored untouched on any failure.
7. `dest/<version>` exists only when fully complete — `ssvs` may list it.
   Dot-prefixed dest entries (`.parts`) never appear in listings.
8. When the pair carried a `sha256`, the digest is recorded after finalize
   in `$SSVD_HOME/cache/<program>/<version>.json` as
   `{version, sha256, archive, url}` (`archive` = the staged name; a cache
   write failure warns but never fails the fetch). Best-effort by design —
   it backs `check`.

Stage lines announce each phase before it runs (`fetching <version>:
download` / `verify` / `install` / `finalize`), then `fetched <version>`.
Download progress: on a TTY an in-place throttled line (percent + sizes when
the total is known, bytes otherwise); off it, one line per 10% milestone.
Progress never affects selection, finalize, or exit codes.

### 4.1 Environment for the install script

The script runs with cwd = `TMP` and the environment passing through
untouched, plus the manifest `variables`, plus:

| Variable | Value |
|---|---|
| `PROGRAM` | program name |
| `VERSION` | version dir name (final) |
| `ARCHIVE` | path to the staged archive inside `TMP` |
| `DEST` | resolved dest dir (informational — writing to it is not part of the contract) |
| `TMP` | temp workspace dir |
| `SSVD_HOME` | base dir |

stdout is ignored; stderr surfaces only on failure.

---

## 5. CLI Commands

```
ssvd register [program] <path> [--copy]   # folder or zip/tar.gz; pointer or copy record
ssvd unregister <program> [--purge]       # remove record; --purge also deletes dest
ssvd update [program]                     # refresh cached versions from the source
ssvd list [program] [--page-size N] [--refresh] [--tag G] [--search S]
ssvd fetch [program] [version] [--all] [--force] [--refresh] [--tag G] [--search S]
ssvd current <program>                    # version dirs present in dest
ssvd check <program> <version>            # verify stored sha256 digests
```

Behavior notes:

- **register**: as per 3.3. All-or-nothing: nothing is stored unless the
  smoke test passed; prints `found N versions`; seeds the versions cache.
- **update**: run the versions script live for one (or, with no argument,
  every registered) program and rewrite `versions.jsonl`; attempts each
  program, exits 1 if any failed.
- **list**: numbered, newest-first in **natural order** (matching ssvs:
  `b5000` before `b4000`, `v1.10` before `v1.9`; index 1 = newest) so
  indexes are interchangeable between `ssvd list` and `ssvs use`. `date` is
  displayed but does not drive ordering. Columns: version, date, tags; mark
  versions already in `dest` with `✓`. The cached stream is served offline
  (its age printed first); `--refresh` runs the versions script live.
  `--tag` filters on tag groups (OR within a comma-separated group, AND
  across repeats); `--search` keeps versions containing a substring. Paging
  mirrors ssvs: auto-page by fixed size (ENTER next, `p` previous, `q`
  stop; numbers stay global across pages); on a terminal each page turn
  erases the previous page cycle in place (`\x1b[{n}A\x1b[0J`), the final
  page stays as printed; `--page-size N` forces pages of
  N lines, `0` prints everything, negative rejected; when stdin is not a
  terminal, print everything, never prompt. With no program arg: dest-based
  one-liners per registered program (TTY: picker first — a selection
  erases the program list in place before the version listing).
- **fetch**: as per section 4. With no program arg: TTY picker over the
  registered programs (cancel exits 0 silently; a selection erases the
  program list in place), non-TTY prints the
  numbered program list and exits 1. Version accepts a name or a 1-based
  index from `list`. `--tag`/`--search` filter the pair stream before
  selection (same query contract as `list`), so indices and `--all`
  operate on the matches. With no version: interactive picker on a TTY,
  list-and-exit-1 on non-TTY (same contract as ssvs `use`). Exit 0 on
  success; any step failure exits 1 with `ssvd: <message>` on stderr and
  leaves `dest` clean.
- **unregister**: removes the record, the cache, and (copy mode) the
  `registered/<program>/` copy; pointer sources are never touched — a moved
  pointer still unregisters (default dest for `--purge`); downloads are the
  user's and stay unless `--purge`.
- **check**: recomputes sha256 for the stored archive recorded at fetch
  time; never touches the network. A script that consumed the archive gets a
  loud, named refusal.

Exit codes: `0` success, `1` runtime error (`ssvd: <message>` on stderr,
dest left clean), `2` usage error (argparse default).

---

## 6. Implementation Constraints

- Python 3.12, **stdlib only** (`tomllib`, `urllib.request` or `http.client`
  for downloads, `json`, `hashlib`, `subprocess`, `tempfile`, `argparse`,
  `zipfile`/`tarfile` for archives).
- Single package `ssvd/` + `bin/ssvd` bash launcher (same pattern as ssvs:
  repo root on `PYTHONPATH`, `exec python3 -m ssvd "$@"`).
- Atomic writes everywhere: records, cache, init artifacts — temp file +
  `os.replace`.
- One IO seam: `ssvd/console.py`'s `Console` owns stdin/stdout/stderr and
  TTY detection; constructed once in `cli.main()` and injected downward.
- `GITHUB_TOKEN` passes through to the versions script as-is; authenticated
  sources are handled inside the user's script.
- Tests mirror ssvs: `SSVD_HOME` redirect keeps them out of the real home;
  a local `http.server` fixture stands in for remote sources; scripts are
  exercised with real bash/python/node subprocesses.
- CLI conventions mirror ssvs: natural-order newest-first lists, numbered
  pickers (`q`/EOF cancels with exit 1), terminal paging with `--page-size`
  and non-TTY fallbacks. The small helpers (natural sort, pager, picker)
  are copied from ssvs rather than redesigned — consistency between the two
  CLIs is a feature.

---

## 7. Integration with ssvs

- `dest` folders are ssvs-compatible by construction (versions = directories).
- ssvs defaults to **shim** link mode (`register --link-mode shim`):
  `programs/<program>` is a real directory whose entries are symlinks to the
  active version's bin files, so canonicalizing consumers (e.g. Unsloth
  Studio) keep working across version flips. Registering an ssvd `dest` with
  ssvs therefore needs no special care — either mode works.
- Workflow: `ssvd register llama.cpp examples/llama.cpp-full` →
  `ssvd list llama.cpp` → `ssvd fetch llama.cpp b5124` →
  `ssvs use llama.cpp b5124` (or `ssvs use llama.cpp 1` — indexes agree
  because both tools list newest-first in natural order).
- Optional convenience (v2): `ssvd fetch --use` flips the ssvs exposure after
  finalizing — keeps ssvs unaware of ssvd, ssvd aware of nothing.

---

## 8. Open Questions (deferred, not v1 blockers)

- Pagination for sources with >100 releases (GitHub `per_page`/`page`): the
  versions script can request `?per_page=100`; CLI-level pagination is v2.
- Rate-limit backoff beyond honoring `GITHUB_TOKEN`.
- Mirror/fallback source lists per program (currently one versions script).
- Whether ssvd vendors copies of ssvs's list/picker/pager helpers or the two
  tools eventually share a small common package (v1 decision: copy; revisit
  if they drift).