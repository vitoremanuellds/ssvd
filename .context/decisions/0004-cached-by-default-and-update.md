# 0004 — Cached versions by default, refreshed via `ssvd update`

- **Date:** 2026-12-21
- **Decision:** The versions cache (`cache/<program>/versions.jsonl`) is the default source for `list <program>` and `fetch`; `--cached` is removed. A new `ssvd update [program]` command (no argument: every registered program, continuing past failures, exit 1 if any failed) runs the versions step live and rewrites the cache; `list`/`fetch --refresh` is the one-shot live escape hatch. A missing or malformed cache errors advising `ssvd update <program>` — no silent live fallback; `register` still seeds the cache.
- **Rationale:** apt-style separation — refresh is explicit and deliberate, reads are offline and deterministic. The previous live-by-default `list`/`fetch` re-ran user code and network I/O on every invocation, and `--cached` being opt-in meant the cache was a fallback rather than the contract.
- **Alternatives considered:** keep `--cached` as a no-op alias (rejected — dead flag); `--live` instead of `--refresh` (rejected — `--refresh` states the side effect, it also rewrites the cache); auto-live fallback on a cache miss (rejected — defeats the apt model); no escape hatch at all (rejected — `update` first is a second step when a one-shot live read is wanted).
- **Status:** accepted
