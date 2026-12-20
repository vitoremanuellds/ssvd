# ssvd configuration reference

Everything about the registry config: where it lives, the full schema, the
built-in variables, how the versions step works, and a guide for writing your
own. For the CLI commands themselves, see the [README](../README.md).

## Config file and lifecycle

- One JSON file per program, stored at `$SSVD_HOME/configs/<program>.json`
  (`SSVD_HOME` defaults to `~/.ssvd` and redirects everything).
- A config enters the registry via `ssvd register <file>`: ssvd validates the
  schema, runs the versions step once as a smoke test, then stores it —
  all-or-nothing, a broken config is never stored.
- Registering a program that already exists is an error; unregister it first.
- A `program` argument on `register` wins over the config's `program` field;
  the stored config is rewritten to match.
- After that the config is the source of truth: every `ssvd list <program>`
  and `ssvd fetch` runs its versions step live.

## Schema

Top-level keys — anything else is rejected (typos fail loudly, first
violation wins):

| Key | Type | Required | Meaning |
|---|---|---|---|
| `program` | string | yes | Program name; becomes the config file name |
| `versions` | object | yes | The versions step — how versions are discovered |
| `dest` | string | no | Folder receiving finalized version dirs |
| `before` | list of strings | no | Bash hooks run before each download |
| `after` | list of strings | no | Bash hooks run after each download |
| `variables` | string → string map | no | Template variables for the versions step |

Field rules, exactly as `register` enforces them:

- `program`: non-empty; letters, digits, underscore, dot, and dash only
  (`[\w.-]+`); no `..`.
- `dest`: a string; `~` is expanded. Defaults to
  `$SSVD_HOME/programs/<program>`.
- `before` / `after`: lists of strings; each entry is one bash command.
- `variables`: maps strings to strings — the legal home for your knobs.

### The versions step

`versions` is an object with up to four keys (unknown keys rejected):

| Key | Type | Default | Meaning |
|---|---|---|---|
| `use` | string | `"bash"` | Interpreter: `bash`, `python`, or `js` |
| `url` | list of strings | — | Source URLs to fetch |
| `before` | list of strings | — | Code run before fetching (sets variables) |
| `after` | list of strings | — | Code run after fetching (emits the pairs) |

At least one of `url` / `after` is required; a bare-string `url` is an error
(it must be a list). The keys give three modes:

1. **url only** — the source itself returns normalized pairs; ssvd fetches
   each url and passes the bodies straight through.
2. **url + after** — ssvd fetches each url into a file; `after` reads those
   files and emits pairs. The common mode for real-world APIs.
3. **after only** — ssvd fetches nothing; `after` emits pairs from anything
   (a local script, a mirror, hand-curated data).

## Built-in variables

There are three families — `{VAR}` templates in urls, the versions-step
environment, and the root-hook environment. They do not mix: templates are
substituted in urls only; everything else arrives as plain environment
variables or files.

### `{VAR}` templates in `url`

Every `{name}` placeholder inside a `versions.url` entry resolves in this
order:

1. variables defined in the step's `before` (shell variables in bash;
   module-level names in python; scope names in js),
2. the config's `variables` map,
3. built-ins: `{program}` and `{dest}`.

An unresolved name is an error. Example:

```json
{
  "versions": {
    "url": ["https://example.com/{program}/releases.json"]
  }
}
```

Templates are **not** substituted anywhere else: the step's `before`/`after`
are your code verbatim, and root hooks have their own fixed placeholders
(below).

### Versions-step environment

`before` and `after` run as one script in the `use` interpreter, with these
variables set (plus your whole environment passed through untouched —
authentication is your code's job, e.g. reading `GITHUB_TOKEN`):

| Variable | Contents |
|---|---|
| `SSVD_PROGRAM` | the program name |
| `SSVD_DEST` | the dest folder |
| `SSVD_URLS` | the configured urls, newline-separated |
| `SSVD_VARIABLES` | the config's `variables` map, as a JSON object |
| `SSVD_WORKDIR` | the run's temp work dir |
| `RESULT_FILE_1` … `RESULT_FILE_N` | paths of the fetched bodies, in url order |
| `RESULT_COUNT` | how many bodies were fetched (`N`) |
| `RESULT_FILE` | path of the first body |
| `RESULT` | the first body's content inline — set only when it is ≤ 100 KiB; otherwise unset, with a stderr warning |

stdin is never used for bodies. For anything larger than a page, read
`RESULT_FILE_N` from disk.

### Root-hook environment and placeholders

Each root `before` / `after` entry is one bash command, run via `bash -c` in
the per-version temp workspace, fail-fast (first failure aborts the fetch and
cleans up):

- Environment: `PROGRAM`, `VERSION`, `TAG` (the pair's first tag, or empty),
  `ARCHIVE` (path of the verified archive), `DEST`, `TMP` (the workspace),
  `SSVD_HOME` — plus your existing environment.
- Placeholders substituted into the command string: `{archive}`, `{dest}`,
  `{version}`, `{program}`, `{tmp}`.

```json
"after": [
  "tar -xzf {archive} -C {tmp}",
  "mkdir -p {dest}/{version}",
  "mv {tmp}/* {dest}/{version}/"
]
```

Root hooks are always bash, whatever `use` says.

## How it works

### The versions step, mechanically

- ssvd assembles **one script**: `before` + fetch glue + `after` (or the
  url-only passthrough), and runs it once in a fresh system-temp work dir
  (removed after the run) with the `use` interpreter. Variables set in
  `before` stay in scope for `after` and for url templating — no environment
  diffing. (`$SSVD_HOME/tmp` is the fetch lifecycle's workspace root, not
  this one.)
- The fetch glue GETs each `url` (redirects followed, 60s timeout,
  `User-Agent: ssvd`) and writes the bodies to `result_1..N` files in the
  work dir.
- Any non-zero script exit aborts everything, with the script's stderr
  surfaced — no partial pair streams.

### The pair output contract

The step's stdout is the version list: one JSON object per line
(JSONL). ssvd parses it strictly:

- `version` — required, non-empty string.
- `url` — required, non-empty string.
- `tags` — optional list of strings.
- `sha256` — optional **bare** 64-char hex (no `sha256:` prefix).
- `date` — optional string.
- Extra fields are ignored; blank lines are skipped; a malformed line is an
  error.

When the same `version` appears more than once across urls, the first
occurrence (in url order) wins; duplicates are dropped with a stderr warning.

For display, ssvd sorts pairs newest-first in natural order — `v1.10` before
`v1.9`, `b5000` before `b4000` — so index `1` is always the newest.

### From pairs to folders

`ssvd fetch` takes selected pairs through the lifecycle:

1. **Selection** — by name, by 1-based `list` index, an interactive picker
   (TTY), `--all` (every version missing from dest), `--force` (re-download
   existing ones too).
2. **Download** — streamed to `<dest>/.parts/<version>.part`, sha256 hashed
   while writing; when the pair carried a digest, a mismatch discards the
   partial file and fails.
3. **Workspace** — the verified archive moves into a temp dir under
   `$SSVD_HOME/tmp`; the root `before` hooks run there.
4. **Root `after` hooks** run; they may produce `<dest>/<version>` themselves.
5. **Finalize** — if `after` produced `<dest>/<version>`, it is kept;
   otherwise the workspace becomes `<dest>/<version>`. The rename is atomic:
   the version folder appears only when complete.
6. **Cleanup** — on any failure everything the run created is removed; a
   pre-existing dest is never touched.
7. **Digest record** — a successful fetch records the verified sha256 in
   `$SSVD_HOME/cache/<program>/`, which is what `ssvd check` re-verifies
   against later.

## Authoring guide

Write the config, register it, iterate. `ssvd register` validates the schema
and smoke-tests your source before storing anything, so a bad config fails
immediately with a precise message.

### 1. Pick the mode your source needs

- The source already returns pairs (JSONL per the contract above)? **url
  only** — the config is nearly empty.
- The source returns something else (a releases API, an HTML index)?
  **url + after** — fetch it, then transform.
- No URL to fetch (local mirror, hand-curated list)? **after only**.

### 2. url only

```json
{
  "program": "mytool",
  "versions": {
    "url": ["https://example.com/mytool/versions.jsonl"]
  }
}
```

If `https://example.com/mytool/versions.jsonl` already prints
`{"version": ..., "url": ...}` lines, that is the whole config:

    ssvd register mytool mytool.json
    found 12 versions

### 3. url + after — the common mode

`before` can set variables; the glue fetches each url into `RESULT_FILE_N`;
`after` transforms them into pairs. Here `use: python`, with `after` reading
the first body and emitting pairs:

```json
{
  "program": "mytool",
  "versions": {
    "use": "python",
    "url": ["https://api.example.com/v1/releases"],
    "after": [
      "import json, os",
      "data = json.load(open(os.environ['RESULT_FILE_1'], encoding='utf-8'))",
      "for release in data['releases']:",
      "    print(json.dumps({",
      "        'version': release['tag'],",
      "        'url': release['asset_url'],",
      "        'sha256': release.get('digest', '')",
      "    }))"
    ]
  }
}
```

The whole thing — `before`, glue, `after` — is one script in one process, so
anything `before` defines stays in scope for `after`.

### 4. after only

No `url` key at all; `after` emits the pairs from whatever it has:

```json
{
  "program": "mytool",
  "versions": {
    "use": "bash",
    "after": [
      "ls /mnt/mirror/mytool | grep -E '^v[0-9]' | while read -r v; do",
      "  printf '{\"version\": \"%s\", \"url\": \"file:///mnt/mirror/mytool/%s\"}\\n' \"$v\" \"$v\"",
      "done"
    ]
  }
}
```

### 5. Add knobs with `variables`

`variables` is the schema-legal place for tunables — read them in `after`
via `SSVD_VARIABLES`, or reference them as `{name}` in urls:

```json
{
  "versions": {
    "url": ["https://example.com/{program}/{asset}/releases.json"]
  },
  "variables": { "asset": "ubuntu-x64" }
}
```

### 6. Post-process downloads with root hooks

Root `before`/`after` run per fetched version, in bash, in a workspace that
holds the verified archive at `{archive}` — the place to unpack, install, or
rearrange what a fetch produces:

```json
{
  "before": ["mkdir -p {dest}"],
  "after": [
    "tar -xzf {archive} -C {tmp}",
    "mkdir -p {dest}/{version}",
    "mv {tmp}/* {dest}/{version}/"
  ]
}
```

If no hook produces `<dest>/<version>`, ssvd promotes the workspace itself —
hooks are for when the default (archive as-is) is not what you want.

### The worked example: `examples/llama.cpp.json`

The shipped example ties every piece together:

- `versions.url` — the GitHub releases API.
- `versions.after` (python) — reads `RESULT_FILE_1`, picks one asset per
  release by name prefix, passes `sha256` (stripped of its `sha256:` prefix)
  and `date` through.
- `variables.asset` — the platform knob (`ubuntu-x64`, `macos-arm64`, ...);
  the `after` code reads it from `SSVD_VARIABLES`.
- Root `before` — `mkdir -p {dest}` so the dest exists.
- Root `after` — unpacks the tarball into `{dest}/{version}` and moves the
  archive inside it, so `ssvd check` can re-verify the stored copy.

Two sibling examples go further — `examples/llama.cpp-full.json` and
`examples/llama.cpp-unsloth.json` emit one pair per asset. Since versions
must be unique, they compose each version from the release tag plus the
asset's platform tokens; see [examples/README.md](examples/README.md).

### Pitfalls

- `url` must be a **list** — a bare string is rejected.
- `sha256` in pairs is bare 64-char hex; strip prefixes like `sha256:` in
  your `after` code.
- Unknown keys are rejected anywhere in the config — a typo fails loudly
  rather than being ignored.
- An unresolved `{name}` in a url is an error naming the variable.
- `RESULT` is only set for bodies ≤ 100 KiB — read `RESULT_FILE_N` from disk
  for anything larger.
- Root hooks are always bash, regardless of `use`.
- Your environment passes into the versions step untouched — ssvd never
  injects or strips credentials; authenticate in your own code.