---
name: documentation-maintenance
description: Keep EPICS Barcode Service documentation consistent with the implementation and maintain the mandatory flat prompt/response history in prompts/.
---

# Documentation Maintenance

Use this skill when updating anything under `documentation/`, `README.md`,
`AGENTS.md`, `skills/`, or when creating prompt and response files.

## Documentation map

| File | Owns |
|---|---|
| `README.md` | Overview, formats, quick start, configuration summary, testing, troubleshooting, links |
| `documentation/architecture.md` | Modules, request/generation flow, design decisions |
| `documentation/api-reference.md` | Every endpoint, parameter, header, format rule, error code |
| `documentation/user-guide.md` | End-user instructions and error interpretation |
| `documentation/integration-guide.md` | HTML, backend, reporting, migration from `/generate` |
| `documentation/deployment-guide.md` | Local/Docker/Compose, environment variables, upgrade/rollback, trust boundary |
| `documentation/management-guide.md` | Operations, logs, monitoring, security |
| `documentation/legacy-implementation-review.md` | Historical review of `IMPORT/` - update only to correct facts |
| `prompts/README.md` | Prompt/response convention and history table |
| `skills/README.md` | Skill index |

## Consistency checks before finishing

- Every `BARCODE_*` variable in `src/barcode_service/config.py` appears in
  `deployment-guide.md`, `.env.example` and (if user-relevant) `README.md`.
- Format tables in `README.md`, `api-reference.md` and `user-guide.md` match
  `FORMATS` in `src/barcode_service/barcodes/registry.py` (names, aliases,
  value rules).
- Error codes documented in `api-reference.md` match `errors.py` and the
  handlers.
- Commands shown in docs were actually run in this repository; do not
  present hypothetical commands as working instructions.
- Version strings match `pyproject.toml` and `src/barcode_service/__init__.py`.
- Claims about third-party products (reporting tools, scanners) state
  whether they were tested.

## Prompt and response records (mandatory)

The repository keeps a **flat** `prompts/` directory containing every
development prompt and its response.

When a prompt is executed with `execute <file>.md`:

1. Read the entire prompt first.
2. Create the response in `prompts/` by replacing the prompt's final `.md`
   with `.response.md`, preserving everything else exactly
   (`API-02.validation.md` -> `API-02.validation.response.md`).
3. Never use `prompts/requests/`, `prompts/responses/`, `-response.md`,
   `-results.md` or `.md.response.md`.
4. Include all 13 required sections: task identifier, original prompt
   filename, execution status (`COMPLETE` / `PARTIALLY COMPLETE` / `FAILED` /
   `BLOCKED`), summary, files created, files modified, implementation
   decisions, tests executed, actual results, errors/failures, outstanding
   blockers, remaining work, final status.
5. Separate verified results from unverified reports, assumptions and
   recommendations.
6. Create the response even if the task failed or was blocked; create it
   early and update it as work progresses.
7. Add a row to the history table in `prompts/README.md`.

When writing a new prompt, include the mandatory instruction:

> You must write a complete task response to `./prompts/` using the executed
> prompt's filename. Remove the final `.md` extension and replace it with
> `.response.md`. The response must document changes made, design decisions,
> validation performed, actual results, unresolved issues, and final task
> status. Creating this correctly named response file is mandatory.

A task is not complete until the correctly named response file exists
directly in `prompts/` with accurate content (`AGENTS.md` Section 5).

## Style

- Plain Markdown, tables for reference data, fenced code blocks with the
  shell shown (`bash`; note PowerShell variants where syntax differs).
- Describe actual behaviour in the present tense; mark planned work as such.
- Keep `IMPORT/` references historical; never instruct anyone to modify it.
