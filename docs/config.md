# ssvd program folders

Everything about registering software with ssvd: what a program folder is,
the manifest, the versions and install script contracts, pointer vs copy
registration, and a guide for writing your own. For the CLI commands
themselves, see the [README](../README.md).

## The program folder

A program folder is a directory that ssvd reads, plus whatever else lives
in it (ignored):

```
mytool/
├── ssvd.toml        # the manifest — required
├── versions.py      # the versions script — required (one of three names)
└── install.sh       # the install script — optional
```

Register it with `ssvd register mytool/` — a **pointer** record; ssvd then
runs your scripts, never modifies your folder. `ssvd register --copy mytool/`
(or an archive of the folder) stores a copy under `$SSVD_HOME/registered/`.

Registration is all-or-nothing: ssvd validates the manifest, runs the
versions script once as a smoke test (pairs must parse and be non-empty),
and stores the record only after it passes — printing `found N versions`.

## The manifest

`ssvd.toml`, parsed with Python's stdlib `tomllib`. Three keys, anything
else rejected with the field named:

| Key | Type | Required | Meaning |
|---|---|---|---|
| `program` | string | yes | Program name; `[\w.-]+`, no `..`. Becomes the record file name and the ssvs program name. |
| `dest` | string | no | Folder receiving finalized version dirs (`~` expanded). Default: `$SSVD_HOME/programs/<program>`. |
| `variables` | string → string map | no | Knobs merged into the versions-script environment. |

```toml
program = "mytool"
dest = "~/dl/mytool"

[variables]
channel = "stable"
```

## The versions script

Fixed names — `versions.py`, `versions.js`, or `versions.sh` — with the
interpreter taken from the extension (`python3`, `node`, `bash`). It does
everything: fetch whatever it likes and print the version list to stdout.

- Runs with cwd = the folder; your whole environment passes through, plus
  the manifest `variables`. Authentication is your script's job (read
  `GITHUB_TOKEN` yourself).
- Non-zero exit or unparseable stdout fails loudly with your script's stderr
  — ssvd keeps no partial results.
- The same `version` printed twice: first wins, later ones are dropped with
  a warning.

### The pair output contract

stdout is the version list: one JSON object per line (JSONL), parsed
strictly:

- `version` — required, non-empty string. It names the folder
  (`<dest>/<version>`), so versions must be unique.
- `url` — required, non-empty string. What `ssvd fetch` downloads.
- `tags` — optional list of strings; displayed, filterable with `--tag`.
- `sha256` — optional **bare** 64-char hex (no `sha256:` prefix); verified
  at download time and recorded for `check`.
- `date` — optional string; displayed, never drives ordering.

Extra fields are ignored; a malformed line is an error.

## The install script

Optional, fixed names — `install.sh`, `install.py`, `install.js` — same
interpreter mapping. It replaces the old post-download hooks: after the
verified archive is staged in a temp workspace, your script runs there and
may unpack, rearrange, or enrich whatever the fetch produces.

**It works inside `$TMP` only.** `dest` belongs to ssvd: when your script
exits 0, ssvd moves the workspace to `<dest>/<version>` — atomically, and
only when complete.

The environment passes through, plus the manifest `variables`, plus:

| Variable | Contents |
|---|---|
| `PROGRAM` | the program name |
| `VERSION` | the version's folder name |
| `ARCHIVE` | path to the staged archive inside `$TMP` |
| `DEST` | the resolved dest dir (informational — don't write to it) |
| `TMP` | the workspace dir |
| `SSVD_HOME` | the base dir |

cwd is `$TMP`. stdout is ignored; a non-zero exit fails the fetch with your
script's stderr, and everything the run created is cleaned up.

Without an install script, the fetched archive simply lands in
`<dest>/<version>/<archive>` as-is.

## Pointer vs copy

| Registration | Record | Source of truth |
|---|---|---|
| `ssvd register mytool/` | `mode: pointer` | your folder — edit the scripts in place, `ssvd update` picks changes up without re-registering |
| `ssvd register --copy mytool/` | `mode: copy` | `$SSVD_HOME/registered/mytool/` |
| `ssvd register mytool.zip` | `mode: copy` | extracted into `$SSVD_HOME/registered/mytool/` |

- Archives (`.zip`, `.tar.gz`, `.tgz`) must hold the manifest at the root or
  in a single top-level folder; members that would escape the destination
  (absolute paths or `..`) are rejected.
- A CLI `program` argument wins over the manifest's `program` field.
- `unregister` removes the record, ssvd's cache, and (copy mode) the copy —
  never your pointer folder; downloaded versions stay unless `--purge`.

## From pairs to folders

`ssvd fetch` takes selected pairs through the lifecycle:

1. **Selection** — by name, by 1-based `list` index, an interactive picker
   (TTY), `--all` (every version missing from dest), `--force` (re-download
   existing ones too).
2. **Download** — streamed to `<dest>/.parts/<version>.part`, sha256 hashed
   while writing; a digest mismatch discards the partial file and fails.
3. **Workspace** — the verified archive moves into a temp dir under
   `$SSVD_HOME/tmp`, named by the URL's basename so scripts can switch on
   its extension.
4. **Install** — the optional install script runs there.
5. **Finalize** — the workspace becomes `<dest>/<version>`; the rename is
   atomic, so the version folder appears only when complete.
6. **Cleanup** — on any failure everything the run created is removed; a
   pre-existing dest is never touched.
7. **Digest record** — a successful fetch records the verified sha256 in
   `$SSVD_HOME/cache/<program>/`, which is what `ssvd check` re-verifies
   against later.

## Authoring guide

Write the folder, register it, iterate. `ssvd register` validates the
manifest and smoke-tests your source before storing anything, so a broken
folder fails immediately with a precise message.

### 1. The minimal versions script

If you can already print pair lines, that's the whole program:

```python
#!/usr/bin/env python3
# mytool/versions.py
import json

print(json.dumps({"version": "v1.1", "url": "https://example.com/mytool-1.1.tar.gz"}))
print(json.dumps({"version": "v1.0", "url": "https://example.com/mytool-1.0.tar.gz"}))
```

    ssvd register mytool mytool/
    found 2 versions

### 2. The common case — a releases API

Fetch, filter, emit. This shape queries the GitHub releases API and picks
one asset per release:

```python
#!/usr/bin/env python3
# mytool/versions.py
import json, os, urllib.request

repo = os.environ.get("REPO", "acme/mytool")
request = urllib.request.Request(
    f"https://api.github.com/repos/{repo}/releases",
    headers={"User-Agent": "ssvd"},
)
with urllib.request.urlopen(request, timeout=30) as r:
    releases = json.load(r)

for release in releases:
    if release.get("draft"):
        continue
    for asset in release["assets"]:
        if asset["name"].startswith("mytool-linux-x64"):
            digest = asset.get("digest", "")
            print(json.dumps({
                "version": release["tag_name"],
                "url": asset["browser_download_url"],
                "sha256": digest.removeprefix("sha256:"),
                "date": release.get("published_at"),
            }))
            break
```

With `REPO` in the manifest's `variables`, the knob is editable without
touching the script:

```toml
[variables]
REPO = "acme/mytool"
```

### 3. Unpack downloads with an install script

When the archive isn't what you want in `<dest>/<version>` — you want its
contents — add an install script:

```bash
#!/usr/bin/env bash
# mytool/install.sh
set -euo pipefail

case "$ARCHIVE" in
  *.zip) unzip -q "$ARCHIVE" -d "$TMP" ;;
  *.tar.gz) tar -xzf "$ARCHIVE" -C "$TMP" ;;
  *) echo "install: unknown archive format: $ARCHIVE" >&2; exit 1 ;;
esac
```

The unpacked contents — plus the archive itself — land in
`<dest>/<version>`; `ssvd check` can still re-verify the stored copy.

### The worked examples: `examples/`

The shipped examples implement all of the above against real sources —
`examples/llama.cpp-full` (every ggml-org llama.cpp build, one pair per
asset) and `examples/llama.cpp-unsloth` (the unslothai prebuilds). Since
versions must be unique, they compose each version from the release tag
plus the asset's platform tokens — see
[examples/README.md](../examples/README.md).

### Pitfalls

- `sha256` in pairs is bare 64-char hex; strip prefixes like `sha256:` in
  your script.
- Versions name the dest folder — duplicates are dropped (first wins), and
  `..` or slashes are rejected.
- The install script must not write to `$DEST`; ssvd owns the move into
  dest, and anything outside `$TMP` at cleanup is discarded.
- Unknown manifest keys are rejected — a typo fails loudly rather than
  being ignored.
- Your environment passes into both scripts untouched — ssvd never injects
  or strips credentials; authenticate in your own code.
- GitHub's unauthenticated API is 60 requests/hour per IP; a `GITHUB_TOKEN`
  header in your script lifts it.