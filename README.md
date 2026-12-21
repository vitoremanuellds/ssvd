# ssvd

Simple Software Version Downloader — discover software versions from any
source, download them with sha256 verification, and finalize them into folders
that [ssvs](https://github.com/vitoremanuellds/ssvs) can activate. No dependencies beyond Python.

First target: llama.cpp GitHub releases. A small JSON config tells ssvd where
versions live and how to fetch them; ssvd owns the whole lifecycle — source
query, download, verify, post-processing hooks, atomic finalize.

## Requirements

- Python 3.12+ (stdlib only — no dependencies)
- bash (root hooks and the versions step run through it)

## Install

Put the `ssvd` package somewhere, e.g. a clone of this repo. The repo's
`bin/ssvd` launcher runs the CLI directly — optionally put `bin/` on your
PATH. Everything else is `python -m ssvd`.

All state lives under `$SSVD_HOME` (default `~/.ssvd`):

- `configs/` — one registry JSON per program
- `programs/<program>/` — default destination; finalized version folders
- `cache/` — per-version digest records backing `check`
- `tmp/` — scratch space for in-flight fetches

`SSVD_HOME` redirects everything, which keeps tests and alternate installs
out of your real home.

## Usage

Examples use `ssvd` — either the repo's `bin/ssvd` launcher (with `bin/` on
PATH) or an alias for `python -m ssvd`.

Register a program from a config file — ssvd validates the schema,
smoke-tests the source once, and stores it (all-or-nothing):

    ssvd register llama.cpp examples/llama.cpp.json
    found 100 versions

Refresh the cached versions list — like `apt update`, `list` and `fetch`
read only the local cache until you do:

    ssvd update llama.cpp
    updated llama.cpp: 100 versions

    ssvd update            # every registered program

List available versions, numbered newest-first; a ✓ marks versions already in
the destination. The list comes from the cache (age shown first); use
`--refresh` to query the source live and refresh the cache instead:

    ssvd list llama.cpp
    cached a few seconds ago
    1. b13525 ✓
    2. b13524

Fetch a version by name or by its 1-based index from `list`. With no version,
ssvd prompts with a numbered picker on a terminal (`q`/EOF cancels — nothing
changes):

    ssvd fetch llama.cpp b13525
    fetched: b13525

    ssvd fetch llama.cpp --all        # every missing version
    ssvd fetch llama.cpp b13525 --force   # re-download an existing one
    ssvd fetch llama.cpp --refresh    # live source + refresh cache, then picker

Show which versions are present in the destination:

    ssvd current llama.cpp
    b13525

Verify a stored version against the digest recorded at fetch time — re-hashes
the archive, never touches the network:

    ssvd check llama.cpp b13525
    ok b13525

Remove a program. The config (and ssvd's cache for it) goes; downloads are
yours and stay unless you ask otherwise:

    ssvd unregister llama.cpp            # config only
    ssvd unregister llama.cpp --purge   # ... and the destination too

Errors print as `ssvd: <message>` on stderr with exit code 1; the destination
is never left half-written.

## Configuration

Each program is one JSON config that tells ssvd where its versions live and
how to discover them: source urls, optional transform code, template
variables, and per-download hooks. `ssvd register` validates the schema,
smoke-tests the source, and stores the config all-or-nothing.

The full reference — every field and validation rule, the built-in
variables, how the versions step works, and a guide for writing your own
config — lives in [docs/config.md](docs/config.md).
`examples/` holds three working llama.cpp configs — see
[examples/README.md](examples/README.md).

## The llama.cpp example, end to end

`examples/llama.cpp.json` queries the GitHub releases API and picks one asset
per release. The platform is a knob — edit `variables.asset` to switch
(`ubuntu-x64`, `ubuntu-arm64`, `macos-arm64`, `win-cpu-x64`, ...):

    ssvd register llama.cpp examples/llama.cpp.json
    ssvd list llama.cpp
    ssvd fetch llama.cpp 1
    ssvd check llama.cpp b13525

Each fetched version lands as a complete folder under the destination
(`$SSVD_HOME/programs/llama.cpp` by default) — the archive itself stays
inside the version folder so `check` can re-verify it.

Two sibling configs cover the whole release matrix instead of one asset per
release — `llama.cpp-full.json` (every ggml-org build) and
`llama.cpp-unsloth.json` (the unslothai prebuilds). Since ssvd requires
unique versions, they compose each version from the release tag plus the
asset's platform tokens — see [examples/README.md](examples/README.md).

Hand the destination to ssvs and activate:

    ssvs register llama.cpp ~/.ssvd/programs/llama.cpp
    ssvs use llama.cpp 1

The indexes agree because both tools list newest-first in natural order
(`b13525` before `b13524`), and ssvs discovers version folders at runtime —
every `ssvd fetch` just widens what `ssvs use` can activate.

## Paging

Long lists page automatically — the default page size is 10.
Controls: ENTER for the next page, `p` for the previous page, `q` to stop.
Numbers stay global across pages. In an interactive picker a number selects
that version; in a plain listing a number cancels. `--page-size 0` prints
everything without prompting; a negative value is rejected. When stdin is
not a terminal (pipes, cron), ssvd prints everything and never prompts — an
interactive `fetch` then prints the list and exits 1.

## Notes

- Versions are ordered newest-first in natural order; index `1` is the newest.
- A version folder exists only when fully complete — download, verify, and
  hooks all succeeded. Failed fetches clean up after themselves.
- Configs are the source of truth for where versions come from; ssvd owns the
  lifecycle, your config owns the source knowledge.

## License

MIT — see [LICENSE](LICENSE).