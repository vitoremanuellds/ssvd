# Context index

Each context file starts with a `## Resume` block (Covers / Entry points / State).
The `Description` column mirrors each file's Resume `Covers` line.

| Name | Description | Status |
|---|---|---|
| `project.md` | ssvd's mission, scope, tech stack, directory layout, and relationship to ssvs | current |
| `architecture.md` | ssvd's architecture — CLI surface, program-folder registration, versions-script runner, fetch lifecycle | current |
| `conventions.md` | implementation constraints and conventions ssvd follows, mostly mirroring ssvs | current |

## Decisions

Significant design rationale lives in `.context/decisions/`, one file per decision
(`NNNN-{slug}.md`, recording decision, rationale, alternatives, status). `_index.md`
does not table them — read the folder directly.