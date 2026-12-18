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
    "url": ["https://api.github.com/repos/{REPO}/releases"],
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
  "url": ["..."],         // list of source urls; optional if after present
  "after": [ ... ]        // optional if url present
}
```

Flow — **one process per versions step**. The CLI assembles a single script in
the `use` interpreter — the `before` commands, a fetch glue snippet, and the
`after` commands — and runs it once; the script's stdout is the result.

1. `before` commands run first inside the script; their variables are
   available for `url` templating (bash: exported shell vars).
2. The glue resolves each `url` at runtime with `{VAR}` placeholders from
   `variables`, before-produced variables, and built-ins (`{program}`,
   `{dest}`), and fetches them in order (GET, follow redirects). `url` is a
   **list of source urls** (several sources for the same program); a bare
   string is invalid. Fetch tooling per interpreter: bash → `curl`, else
   `wget`, else python3 urllib; python → urllib; js → built-in `fetch`
   (node). Authenticated sources (e.g. GitHub API rate limits) are the
   script's job: the script inherits the CLI environment as-is (including
   `GITHUB_TOKEN`) and reads it itself (python `os.environ`, node
   `process.env`).
3. The glue writes each full body to a file in the step's work dir and exposes
   it to the rest of the script:
   - env `RESULT_FILE_1` .. `RESULT_FILE_N` (full body of each source, in url
     order) and `RESULT_COUNT` (`N`),
   - env `RESULT` and `RESULT_FILE` = the first body, set only when it is
     ≤ 100 KiB (above that, unset, with a warning on stderr).
   stdin is not used for bodies.
4. `after` must print **normalized pairs** to stdout, one JSON object per line:

```json
{"version": "b5123", "url": "https://...zip", "tags": ["cuda"], "sha256": "2151b6...", "date": "2025-06-03T12:00:00Z"}
```

`version` and `url` required; `tags`, `sha256` (bare hex, no `sha256:`
prefix), `date` optional. Extra fields are ignored.

The pair streams of all sources form one stream: if the same `version`
appears more than once, the **first occurrence (url order) wins** and later
duplicates are dropped with a warning; differing fields on a dropped
duplicate are ignored. The rule applies uniformly in every mode.

Modes:

| url | after | Meaning |
|---|---|---|
| set | absent | Sources already return normalized pairs; the glue prints the fetched bodies to stdout; CLI parses. |
| set | present | Fetch, then transform (`RESULT_FILE_1..N` → pairs on stdout). |
| absent | present | Transform-only: commands produce pairs (offline/scripted source); `RESULT_COUNT=0`. |
| absent | absent | Invalid; `register` must reject. |

Interpreter contract (identical for all three — the CLI never parses user
code):

- The whole step is one script in the `use` interpreter; stdout *is* the result.
- Bodies arrive via `RESULT_FILE_1..N` (and `RESULT`/`RESULT_FILE` for the
  first when small); stdin is not used for bodies.
- Exit 0 = success; non-zero aborts with the script's stderr shown.

`RESULT` size guard: `RESULT` (inline first body) is set only when ≤ 100 KiB;
above that it is unset and a warning goes to stderr — scripts should rely on
`RESULT_FILE*` (env vars are bounded ~128 KiB on Linux).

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
5. Create temp dir `TMP` (under `$SSVD_HOME/tmp`, same filesystem as dest);
   move the verified `.part` into `TMP` — the version workspace always
   contains the artifact, and `{archive}` points at the `TMP` copy.
6. Run root `before` (bash), then root `after` commands sequentially with env
   (see 4.1). Fail-fast: first non-zero exit aborts; the `.part`, `TMP`, and
   any partial `dest/<version>` are removed — dest stays clean.
7. Finalize: if `after` produced `<dest>/<version>`, done. Otherwise `TMP`
   becomes `<dest>/<version>` via `os.rename`/move semantics (atomic on the
   same filesystem; cross-device falls back to `shutil.move`; `.parts` and
   temp on `$SSVD_HOME`). With `--force` over an existing dir, the old dir is
   swapped aside only at finalize and restored untouched on any failure.
8. `dest/<version>` exists only when fully complete — `ssvs` may list it.
   Dot-prefixed dest entries (`.parts`) never appear in listings.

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
ssvd register [program] <config.json>          # validate, smoke-test, store
ssvd unregister <program> [--purge]            # remove config; --purge also deletes dest
ssvd list [program] [--page-size N]            # numbered, newest-first; ✓ = in dest
ssvd fetch <program> [version] [--all] [--force]  # download + finalize
ssvd current <program>                         # version dirs present in dest
ssvd check <program> <version>                 # verify sha256 of downloaded folder's archive metadata
```

Behavior notes:

- **register**: `program` is optional — without it the config's `program`
  field is used; with both, the CLI argument wins and the stored config is
  rewritten to match. Validate schema (program name regex, `use` ∈ {bash,
  python, js}, url/after combination rule, template variables resolvable —
  resolvability is enforced by the smoke test, not statically), then smoke-test
  the source once (run the versions step once). **All-or-nothing**: store at
  `$SSVD_HOME/configs/<program>.json` only after a successful smoke test, then
  print `found N versions`. An already-registered program is an error
  (`unregister` it first). A broken source fails loudly: exit 1, nothing
  stored.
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
- `GITHUB_TOKEN` is passed through to the versions-step script as-is;
  authenticated sources (e.g. GitHub API) are handled inside the user's script.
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
