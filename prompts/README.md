# Prompts

This directory is the permanent, flat history of development instructions
given to coding agents and the responses they produced.

## Layout

- Every prompt is a Markdown file directly in `prompts/`.
- Every executed prompt has a response file **next to it**, also directly in
  `prompts/`.
- There are no subdirectories. Do not create `prompts/requests/` or
  `prompts/responses/`.

## Naming convention

Prompts: `<TASK-ID>-<short-description>.md`, e.g.
`BS-001-Project-Initialization.md`, `API-002-svg-output.md`.

Responses: take the executed prompt's filename, remove the final `.md` and
append `.response.md`:

| Prompt | Response |
|---|---|
| `BS-001.md` | `BS-001.response.md` |
| `BS-001-project-initialization.md` | `BS-001-project-initialization.response.md` |
| `API-02.validation.md` | `API-02.validation.response.md` |
| `Docker-R2.1.md` | `Docker-R2.1.response.md` |

Capitalization, punctuation and internal periods are preserved exactly.
Incorrect: `BS-001.md.response.md`, `BS-001-response.md`, `BS-001-results.md`.

## Executing a prompt

Instruct the agent with:

```
execute <prompt-file>.md
```

The agent must read the whole prompt, carry it out, and write the response
file. **A chat reply alone does not complete a prompt** - the correctly named
response file must exist in this directory, even when the task failed or was
blocked.

## Required response content

1. Task identifier
2. Original prompt filename
3. Execution status: `COMPLETE`, `PARTIALLY COMPLETE`, `FAILED` or `BLOCKED`
4. Summary of work performed
5. Files created
6. Files modified
7. Important implementation decisions
8. Tests executed
9. Actual test results
10. Errors or failures
11. Outstanding blockers
12. Remaining work
13. Final task status

Verified results, reported-but-unverified results, assumptions and
recommendations must be clearly distinguished.

## Writing a new prompt

Include a task identifier, a clear objective, boundaries, validation
expectations, and this mandatory instruction (or an equivalent):

> You must write a complete task response to `./prompts/` using the executed
> prompt's filename. Remove the final `.md` extension and replace it with
> `.response.md`. The response must document changes made, design decisions,
> validation performed, actual results, unresolved issues, and final task
> status. Creating this correctly named response file is mandatory.

The full convention is also recorded in the root `AGENTS.md` (Section 5) and
in `skills/documentation-maintenance/SKILL.md`.

## History

| Prompt | Response | Summary |
|---|---|---|
| `BS-001-Project-Initialization.md` | `BS-001-Project-Initialization.response.md` | Initial project creation from the `IMPORT/` prototype |
| `BS-003-Exact-Barcode-Image-Dimensions.md` | `BS-003-Exact-Barcode-Image-Dimensions.response.md` | `height` now means exact delivered image height for all formats; `dimensions_too_small` error |
| `BS-003.A-exact-image-width.md` | `BS-003.A-exact-image-width.response.md` | Optional `width` on `/barcode` = exact delivered image width; works alone or with `height` |
| `BS-004-diagnostics-dashboard.md` | `BS-004-diagnostics-dashboard.response.md` | Read-only `/diagnostics` dashboard and `/api/diagnostics/*` API; request accounting in middleware; trusted-proxy caller identity |
