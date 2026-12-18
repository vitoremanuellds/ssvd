# 0002 — Strict registry config validation: reject unknown keys, fail on first violation

- **Date:** 2026-12-18
- **Decision:** `validate_config` rejects unknown top-level and versions-step keys instead of ignoring them, and raises `SsvdError` with the field path on the first violation rather than collecting all violations.
- **Rationale:** config typos should fail loudly at register time — an ignored key silently changes behavior (e.g. a misspelled `urls` list falling back to transform-only mode); the first-violation message keeps errors simple and actionable.
- **Alternatives considered:** ignore-unknown keys (rejected — typos pass silently); collecting all violations into one report (rejected — more code, marginal benefit for small configs).
- **Status:** accepted