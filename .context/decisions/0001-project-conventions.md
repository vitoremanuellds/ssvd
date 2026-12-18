# 0001 — Project-wide conventions: Python 3.12, SOLID/IO seam, GWT tests, small files

- **Date:** 2026-12-18
- **Decision:** ssvd adopts four project-wide defaults: (1) Python 3.12 as the floor and target; (2) SOLID principles with a dedicated IO module (`ssvd/console.py`, a `Console` instance injected from `main()`) that every other module uses instead of touching stdin/stdout/stderr directly; (3) tests written Given-When-Then with `# arrange` / `# act` / `# assert` comment-delimited blocks; (4) no god classes — one responsibility per module, small files, split as they grow. Recorded in `AGENTS.md` so every task inherits them.
- **Rationale:** the user set these as defaults while planning the skeleton task; consistency and reviewability across the whole codebase were the goal.
- **Alternatives considered:** broad Python 3.x compatibility instead of a 3.12 pin (rejected — ssvs already pins 3.12); letting modules use `sys.std*` directly (rejected — makes testing and TTY handling ad hoc); pytest-style tests (rejected — ssvs uses unittest, helpers and patterns are copied from it).
- **Status:** accepted