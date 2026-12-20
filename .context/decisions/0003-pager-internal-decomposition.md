# 0003 — Decompose the pager's `paginate` into smaller internal helpers

- **Date:** 2026-12-21
- **Decision:** `ssvd/pager.py`'s `paginate` is decomposed into private helpers (`_print_items` for numbered-line printing, `_read_command` for the hint/prompt/read cycle), leaving the main loop a flat command dispatch. Public API, behavior, and output format stay identical to the ssvs original.
- **Rationale:** the ~50-line loop mixed range printing, prompt I/O, and command dispatch in one body; splitting it makes the dispatch readable at a glance. This is the first deliberate internal drift from ssvs — conventions.md already carried "revisit if they drift", and the user approved the drift being noted.
- **Alternatives considered:** keep the monolithic `paginate` for byte-parallelism with ssvs (rejected — readability cost outweighed the mirroring benefit); extract a command-handler object with sentinel results (rejected — more machinery than the flat dispatch needs).
- **Status:** accepted