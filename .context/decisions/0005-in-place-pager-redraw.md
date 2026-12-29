# 0005 — In-place page-turn redraw in the pager

- **Date:** 2026-12-29
- **Decision:** the pager erases the previous page cycle (visible items + 4 framing lines) before printing the next one on a TTY, via a new `Console.erase_block(n)` primitive (`\x1b[{n}A\x1b[0J` — cursor up, erase to end of screen). Stop paths (`q`, EOF, valid selection, final-page ENTER) never erase — the last page stays as printed. Non-TTY output is unchanged (the guard no-ops), keeping pipes and tests byte-identical to ssvs.
- **Rationale:** append-style paging piled every page into scrollback, unlike the download tracker which rewrites its single line in place (`\r`). Multi-line pages need cursor-up escapes, which belong in the IO seam (`console.py`), not the pager. The user requested the behavior explicitly, superseding the "copy from ssvs, don't redesign" convention for this aspect.
- **Alternatives considered:** form-feed screen clear (rejected — old pages accumulate in scrollback); alternate-screen mode like `less` (rejected — every exit path must restore the main screen; heavier than the need). Exact-line erase chosen by the user after seeing the mechanics.
- **Known limitation:** wrapped item lines make the true screen-line count exceed the accounting (no terminal-width math); accepted — version names are short.
- **Status:** accepted