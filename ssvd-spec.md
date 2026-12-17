# Specification: `ssvd`

**Version:** 1.1 · **Date:** 2026-12-17 · **Companion tool:** `ssvs` (Simple Software Version Switcher)

> v1.1: aligned with ssvs changes — interactive pickers, terminal paging,
> natural-order newest-first lists (index 1 = newest), and ssvs's new default
> `shim` link mode.

A lightweight, dependency-free CLI that discovers software versions from any
source (GitHub releases, mirrors, arbitrary URLs) via a small config registry,
downloads selected versions, verifies them, runs user-defined post-processing,
and finalizes them into folders that `ssvs` can activate.

Design principle: **the CLI owns the lifecycle; user configs own the source
knowledge.** Every source is reduced to the same normalized output — JSON lines
of version pairs — through one of three routes (plain URL, URL + transform,
transform-only).

---

## 1. Purpose & Scope

Build a CLI (`ssvd` — Simple Software Version Downloader) that:

- Registers software definitions as JSON configs in a registry directory.
- Lists available versions by running the config's *versions step* (fetch +
  optional transform in bash/python/js).
- Downloads a chosen version (or all missing versions), verifies `sha256` when
  the source provides one, runs root-level `before`/`after` hooks, and moves
  the finished folder atomically into `dest`.
- Produces `dest` layouts directly consumable by `ssvs` (version = directory
  name under `dest`).

**First target:** `ggml-org/llama.cpp` GitHub releases (tags like `b5123`,
asset `llama-<tag>-bin-<os>-<arch>-<backend>.zip`, digests available since
mid-2025).

**Out of scope for v1:**

- Building from source.
- Model weights (`.gguf`) management.
- Parallel downloads, resumable downloads, download queues.
- Windows support beyond "bash via Git-Bash/WSL" (init/hooks assume POSIX).

---

## 2. Directory Layout

Base directory: `$SSVD_HOME` if set, else `~/.ssvd`.

```
$SSVD_HOME/
├── configs/
│   └── <program>.json        # one registry entry per program
└── programs/
    └── <program>/            # default dest; version folders live here
        └── <version>/        # finalized, complete folders only
```

`dest` per config is optional and overrides the default
`$SSVD_HOME/programs/<program>`. Any `dest` may be registered with `ssvs`;
then `ssvd fetch` + `ssvs use` is the full workflow.

Environment contract: `SSVD_HOME` redirects everything (tests, alternate
installs). All paths in configs undergo `~`-expansion.

---

## 3. Registry Config Schema

One JSON file per program: `$SSVD_HOME/configs/<program>.json`.

```json
{
  "program": "llama.cpp",
  "versions": {
    "use": "bash",
    "before": ["export REPO=ggml-org/llama.cpp"],
    "url": "https://api.github.com/repos/{REPO}/releases",
    "after": ["<transform RESULT into version pairs on stdout>"]
  },
  "dest": "~/dl/llama.cpp",
  "before": ["mkdir -p {dest}"],
  "after": [
    "unzip -o {archive} -d {tmp}",
    "mv {tmp}/* {dest}/{version}"
  ]
}
```

### Fields

| Field | Required | Description |
|---|---|---|
| `program` | yes | Program name. Validated: `[\w.-]+`, no `..`. Used as config filename and ssvs program name. |
| `versions` | yes | The *versions step* object (see 3.1). |
| `dest` | no | Folder receiving finalized version dirs. Default: `$SSVD_HOME/programs/<program>`. |
| `before` | no | List of bash commands run before download (env: `PROGRAM`, `DEST`). |
| `after` | no | List of bash commands run after download (env: see 3.3). |
| `variables` | no | Optional map merged into the versions-step environment; usable in `url` templates. |

### 3.1 The versions step

```json
"versions": {
  "use": "bash",          // bash (default) | python | js
  "before": [ ... ],      // optional: set variables/strings for url templating
  "url": "...",           // optional if after present
  "after": [ ... ]        // optional if url present
}
```

Flow:

1. `before` commands run first (interpreter per `use`); their exported
   variables become available for `url` templating.
2. `url` is templated with `{VAR}` placeholders resolved from `variables`,
   `before`-produced variables, and built-ins (`{program}`, `{dest}`). The CLI
   fetches it (GET, follow redirects, `GITHUB_TOKEN` bearer if set).
3. The response is handed to `after` (interpreter per `use`):
   - body on **stdin**,
   - also as env `RESULT` (body; may be truncated for very large responses —
     prefer `RESULT_FILE`), and `RESULT_FILE` (path to the full body).
4. `after` must print **normalized pairs** to stdout, one JSON object per line:

```json
{"version": "b5123", "url": "https://...zip", "tags": ["cuda"], "sha256": "2151b6...", "date": "2025-06-03T12:00:00Z"}
```

`version` and `url` required; `tags`, `sha256` (bare hex, no `sha256:`
prefix), `date` optional. Extra fields are ignored.

Modes:

| url | after | Meaning |
|---|---|---|
| set | absent | URL already returns normalized pairs; CLI parses directly. |
| set | present | Fetch, then transform (`RESULT`/stdin → pairs). |
| absent | present | Transform-only: commands produce pairs (offline/scripted source). |
| absent | absent | Invalid; `register` must reject. |

Interpreter contract (identical for all three — the CLI never parses user
code):

- **bash**: no return statement needed; stdout *is* the result.
- **python / js**: read stdin (or `RESULT_FILE`), print pairs to stdout.
- Exit 0 = success; non-zero aborts with the stage's stderr shown.

`RESULT` size guard: if the body exceeds 100 KiB, warn and rely on
`RESULT_FILE` (env vars are bounded ~128 KiB on Linux).

---

## 4. Download & Finalization Lifecycle

`ssvd fetch <program> [version]`:

1. Run versions step → normalized pairs. Version selection mirrors ssvs
   conventions: a version *name*, or a 1-based *index* from `list`
   (newest-first, index 1 = newest). With no version arg: an interactive
   numbered picker on a TTY (`q`/EOF cancels, nothing changes, exit 1); on
   non-TTY, print the list and exit 1. `--all` selects every pair whose
   folder is missing in `dest`.
2. `--all` skips versions already present in `dest`; `--force` re-downloads
   even existing ones.
3. Download to `<dest>/.parts/<version>.part` (create `.parts` as needed).
4. Verify `sha256` when the pair provides one (stream-hash the `.part`;
   mismatch = hard failure, file discarded).
5. Run root `before` (bash).
6. Create temp dir `TMP`; run root `after` commands sequentially with env
   (see 4.1). Fail-fast: first non-zero exit aborts; temp discarded.
7. Finalize: if `after` produced `<dest>/<version>`, done. Otherwise move the
   completed `TMP` contents into `<dest>/<version>` via `os.replace`/rename
   semantics (atomic on same filesystem; `.parts` and temp on `$SSVD_HOME`).
8. `dest/<version>` exists only when fully complete — `ssvs` may list it.

### 4.1 Environment for root hooks

| Variable | Value |
|---|---|
| `PROGRAM` | program name |
| `VERSION` | version dir name (final) |
| `TAG` | source tag as listed |
| `ARCHIVE` | path to downloaded file |
| `DEST` | resolved dest dir |
| `TMP` | temp workspace dir for `after` |
| `SSVD_HOME` | base dir |

Placeholders `{archive}`, `{dest}`, `{version}`, `{program}`, `{tmp}` are
substituted into hook command strings before execution.

---

## 5. CLI Commands

```
ssvd register <program> <config.json>          # validate, store, smoke-test source
ssvd unregister <program> [--purge]            # remove config; --purge also deletes dest
ssvd list [program] [--page-size N]            # numbered, newest-first; ✓ = in dest
ssvd fetch <program> [version] [--all] [--force]  # download + finalize
ssvd current <program>                         # version dirs present in dest
ssvd check <program> <version>                 # verify sha256 of downloaded folder's archive metadata
```

Behavior notes:

- **register**: validate schema (program name regex, `use` ∈ {bash, python,
  js}, url/after combination rule, template variables resolvable), store at
  `$SSVD_HOME/configs/<program>.json`, then run the versions step once and
  print `found N versions` (fails loudly if the source is broken).
- **list**: numbered, newest-first in **natural order** (matching ssvs:
  `b5000` before `b4000`, `v1.10` before `v1.9`; index 1 = newest) so indexes
  are interchangeable between `ssvd list` and `ssvs use`. `date` is displayed
  but does not drive ordering. Columns: version, date, tags; mark versions
  already in `dest` with `✓`. Paging mirrors ssvs: auto-page by terminal
  height (ENTER next page, `p` previous, `q` stop; numbers stay global across
  pages); `--page-size N` forces pages of N lines, `0` prints everything,
  negative rejected; when stdin is not a terminal, print everything, never
  prompt. With no program arg: numbered one-liners per registered program
  (name + count + newest).
- **fetch**: as per section 4. Version accepts a name or a 1-based index from
  `list`. With no version: interactive picker on a TTY, list-and-exit-1 on
  non-TTY (same contract as ssvs `use`). `--all` fetches every missing
  version. Exit 0 on success; any step failure exits 1 with
  `ssvd: <message>` on stderr and leaves `dest` clean.
- **unregister**: config only by default (downloaded files are the user's);
  `--purge` removes `dest` too. Never deletes silently.
- **check**: recompute sha256 for stored archives when the pair had a digest;
  report ok/mismatch. (v1 may store digests alongside fetch results in
  `$SSVD_HOME/cache/<program>/<version>.json` to make this possible.)

Exit codes: `0` success, `1` runtime error, `2` usage error (argparse
default).

---

## 6. Implementation Constraints

- Python 3, **stdlib only** (`urllib.request` or `http.client` for downloads,
  `json`, `hashlib`, `subprocess`, `tempfile`, `argparse`).
- Single package `ssvd/` + `bin/ssvd` bash launcher (same pattern as ssvs:
  repo root on `PYTHONPATH`, `exec python3 -m ssvd "$@"`).
- Atomic writes everywhere: configs, cache, init artifacts — temp file +
  `os.replace` (pattern already proven in ssvs).
- `GITHUB_TOKEN` env var honored on api.github.com requests (rate limits).
- Tests mirror ssvs: `SSVD_HOME` redirect keeps them out of the real home;
  a local `http.server` fixture stands in for remote sources; transforms are
  exercised with real bash/python subprocesses.
- CLI conventions mirror ssvs: natural-order newest-first lists, numbered
  pickers (`q`/EOF cancels with exit 1), terminal paging with `--page-size`
  and non-TTY fallbacks, atomic writes via temp + `os.replace`. The small
  helpers (natural sort, pager, picker) should be copied from ssvs rather
  than redesigned — consistency between the two CLIs is a feature.

---

## 7. Integration with ssvs

- `dest` folders are ssvs-compatible by construction (versions = directories).
- ssvs now defaults to **shim** link mode (`register --link-mode shim`):
  `programs/<program>` is a real directory whose entries are symlinks to the
  active version's bin files, so canonicalizing consumers (e.g. Unsloth
  Studio) keep working across version flips. Registering an ssvd `dest` with
  ssvs therefore needs no special care — either mode works.
- Workflow: `ssvd register llama.cpp cfg.json` →
  `ssvd list llama.cpp` → `ssvd fetch llama.cpp b5124` →
  `ssvs use llama.cpp b5124` (or `ssvs use llama.cpp 1` — indexes agree
  because both tools list newest-first in natural order).
- Optional convenience (v2): `ssvd fetch --use` flips the ssvs exposure after
  finalizing — keeps ssvs unaware of ssvd, ssvd aware of nothing.

---

## 8. Open Questions (deferred, not v1 blockers)

- Pagination for sources with >100 releases (GitHub `per_page`/`page`): the
  transform script can request `?per_page=100`; CLI-level pagination is v2.
- Rate-limit backoff beyond honoring `GITHUB_TOKEN`.
- Mirror/fallback source lists per program (currently one versions step).
- Whether ssvd vendors copies of ssvs's list/picker/pager helpers or the two
  tools eventually share a small common package (v1 decision: copy; revisit
  if they drift).
