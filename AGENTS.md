<!-- laaw:begin -->
## Workflow

This project uses LAAW. Before doing any task work, read
`.laaw/workflow/workflow.md` and follow it. For planning and implementation,
use the `plan` and `implement` skills; for trivial changes, use `quick-fix`.

## Tool Usage Transparency

Before executing a tool call, briefly explain:

- **Reason:** Why the tool is necessary.
- **Action:** What the tool will do.
- **Expected outcome:** What information or result you expect, if predictable.

After executing a tool call, briefly explain:

- **Result:** What the tool returned and what it means.
- **Evaluation:** Whether the result matched expectations.
- **Issues:** Any errors, unexpected behavior, or limitations.

### Guidelines

- Keep explanations concise and factual. Prefer 1–3 sentences.
- Do not narrate obvious or trivial operations.
- For multiple related tool calls, a single explanation may cover the entire batch.
- Do not invent expected outcomes when they are uncertain.
- If a tool fails or returns unexpected results, explain the issue before deciding how to proceed.
- Use tool results to determine the next action rather than blindly following the original plan.
- Avoid repeating information already communicated.

### Bash command readability

- One command per line, so each step is legible in an approval prompt.
- Chain with the operator at the END of the line, next command on the following line. No backslash needed.
- Never start a line with `&&`, `||`, or `|` — that is a syntax error, not just bad style.
- Use `\` only to split one command's own arguments across lines.
- Never pack unrelated commands onto one line with `;`.

Good:

```
laaw sync workflow . &&
laaw sync skills .agents/skills
```

Not — one unreadable line, and not with the operator leading:

```
laaw sync workflow . && laaw sync skills .agents/skills

laaw sync workflow .
&& laaw sync skills .agents/skills
```

<!-- laaw:end -->

## Project Conventions

Defaults for all ssvd work — tasks must follow these unless explicitly changed:

- **Python 3.12** — the floor and target version (stdlib only).
- **SOLID, single responsibility** — one concern per module/class; no god classes or god files; keep files small and split when they grow.
- **Dedicated IO seam** — all stdin/stdout/stderr and TTY access goes through one module (`ssvd/console.py`, a `Console` instance injected from `main()`); no other module touches the streams directly.
- **Test style** — Given-When-Then, with `# arrange` / `# act` / `# assert` comment-delimited blocks; test method names follow the same format: `test_given_<x>_when_<y>_then_<z>`; one `tests/test_*.py` per module; `unittest`, no pytest.
- **Atomic writes** — temp file + `os.replace` for configs, cache, and any persisted artifact.
- **Helpers from ssvs** — natural sort, pager, and picker are copied from `~/ssvs`, not redesigned.
