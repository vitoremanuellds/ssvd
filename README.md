# ssvd

Simple Software Version Downloader — discover software versions from any
source, download them with sha256 verification, and finalize them into folders
that [ssvs](https://github.com/vitoremanuellds/ssvs) can activate. No
dependencies beyond Python.

First target: llama.cpp GitHub releases. You register a **program folder** —
an `ssvd.toml` manifest plus a versions script that fetches whatever it likes
— and ssvd owns the whole lifecycle: discovery, download, verification, an
optional install script, atomic finalize.

## Requirements

- Python 3.12+ (stdlib only — no dependencies)
- bash, node, or python3 — whichever interpreter your program's scripts use

## Install

Put the `ssvd` package somewhere, e.g. a clone of this repo. The repo's
`bin/ssvd` launcher runs the CLI directly — optionally put `bin/` on your
PATH. Everything else is `python -m ssvd`.

All state lives under `$SSVD_HOME` (default `~/.ssvd`):

- `configs/` — one registration record per program
- `registered/` — copies of `--copy`/archive registrations
- `programs/<program>/` — default destination; finalized version folders
- `cache/` — cached version lists + per-version digest records
- `tmp/` — scratch space for in-flight fetches

`SSVD_HOME` redirects everything, which keeps tests and alternate installs
out of your real home.

## Usage

Examples use `ssvd` — either the repo's `bin/ssvd` launcher (with `bin/` on
PATH) or an alias for `python -m ssvd`.

Register a program folder — ssvd validates the manifest, smoke-tests the
versions script once, and stores a **pointer** record (all-or-nothing): the
folder stays yours, edits are picked up without re-registering:

    ssvd register llama.cpp-full examples/llama.cpp-full
    found 87 versions

    ssvd register --copy mytool/     # store a copy under $SSVD_HOME instead
    ssvd register mytool.zip         # archives register as copies too

Refresh the cached versions list — like `apt update`, `list` and `fetch`
read only the local cache until you do:

    ssvd update llama.cpp-full
    updated llama.cpp-full: 87 versions

    ssvd update            # every registered program

List available versions, numbered newest-first; a ✓ marks versions already in
the destination. The list comes from the cache (age shown first); use
`--refresh` to run the versions script live instead:

    ssvd list llama.cpp-full
    cached a few seconds ago
    1. b13525 ✓
    2. b13524

Fetch a version by name or by its 1-based index from `list`. With no
program, a terminal opens a numbered picker over your registered programs;
without one, the program list is printed and ssvd fails with a usage hint.
With no version, ssvd prompts with a numbered picker on a terminal
(`q`/EOF cancels — nothing changes):

    ssvd fetch llama.cpp-full b13525
    fetching b13525: download
    fetching b13525: verify
    fetching b13525: install
    fetching b13525: finalize
    fetched b13525

    ssvd fetch llama.cpp-full --all        # every missing version
    ssvd fetch llama.cpp-full b13525 --force   # re-download an existing one
    ssvd fetch llama.cpp-full --refresh    # live versions script + refresh cache

`--tag`/`--search` filter the versions first, exactly like `list` — `--all`,
indices, and the picker all see only the matches:

    ssvd fetch llama.cpp-full --all --tag cuda    # every missing cuda build
    ssvd fetch llama.cpp-full --search b135       # pick from b135* versions

Show which versions are present in the destination:

    ssvd current llama.cpp-full
    b13525

Verify a stored version against the digest recorded at fetch time — re-hashes
the archive, never touches the network:

    ssvd check llama.cpp-full b13525
    ok b13525

Remove a program. The record (and ssvd's cache for it) goes; downloads are
yours and stay unless you ask otherwise:

    ssvd unregister llama.cpp-full            # record only; pointer folders untouched
    ssvd unregister llama.cpp-full --purge   # ... and the destination too

Errors print as `ssvd: <message>` on stderr with exit code 1; the destination
is never left half-written.

## Program folders

Each program is a folder: `ssvd.toml` (program name, optional `dest`,
optional `variables`) plus a versions script (`versions.py` / `versions.js` /
`versions.sh`) that prints the version list as JSON lines — and an optional
install script (`install.sh` / `install.py` / `install.js`) that unpacks or
enriches each download in ssvd's temp workspace before finalize.

The full reference — every manifest key, the pair and install contracts,
pointer vs copy registration, and a guide for writing your own — lives in
[docs/config.md](docs/config.md). `examples/` holds two working llama.cpp
folders — see [examples/README.md](examples/README.md).

## The llama.cpp example, end to end

`examples/llama.cpp-full` queries the GitHub releases API and emits one pair
per binary asset — every ggml-org build of every release:

    ssvd register llama.cpp-full examples/llama.cpp-full
    ssvd list llama.cpp-full
    ssvd fetch llama.cpp-full 1
    ssvd check llama.cpp-full b13525

Each fetched version lands as a complete folder under the destination
(`$SSVD_HOME/programs/llama.cpp-full` by default) — its `install.sh` unpacks
the archive there, so the version dir holds the contents plus the archive
itself, and `check` can re-verify the stored copy.

A sibling example, `examples/llama.cpp-unsloth`, covers the unslothai
prebuilds the same way. Since ssvd requires unique versions, both compose
each version from the release tag plus the asset's platform tokens — see
[examples/README.md](examples/README.md).

Hand the destination to ssvs and activate:

    ssvs register llama.cpp-full ~/.ssvd/programs/llama.cpp-full
    ssvs use llama.cpp-full 1

The indexes agree because both tools list newest-first in natural order
(`b13525` before `b13524`), and ssvs discovers version folders at runtime —
every `ssvd fetch` just widens what `ssvs use` can activate.

## Paging

Long lists page automatically — the default page size is 10.
Controls: ENTER for the next page, `p` for the previous page, `q` to stop.
On a terminal each page turn erases the previous page in place, so the
screen shows one page at a time; the page you stop on stays. Numbers stay
global across pages. In an interactive picker a number selects
that version; in a plain listing a number cancels. `--page-size 0` prints
everything without prompting; a negative value is rejected. When stdin is
not a terminal (pipes, cron), ssvd prints everything and never prompts — an
interactive `fetch` then prints the list and exits 1.

## Notes

- Versions are ordered newest-first in natural order; index `1` is the newest.
- A version folder exists only when fully complete — download, verify, and
  install all succeeded. Failed fetches clean up after themselves.
- The program folder is the source of truth for where versions come from;
  ssvd owns the lifecycle, your scripts own the source knowledge.

## License

MIT — see [LICENSE](LICENSE).