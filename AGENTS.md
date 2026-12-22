# AGENTS.md

Instructions for GitHub Copilot and other coding agents working in this
repository. These rules are permanent and apply to every task.

## 1. Project understanding

Before making changes:

1. Read `README.md`.
2. Read the documentation relevant to the task under `documentation/`
   (`architecture.md` for structure, `api-reference.md` for contracts).
3. Inspect the implementation you are about to change under
   `src/barcode_service/`.
4. Review the existing tests under `tests/` for the affected area.
5. Check `skills/` for a skill covering the task and follow it.
6. Follow the conventions already present in the code (module layout, error
   types, settings handling, test style).

## 2. Scope control

- Preserve existing working functionality and established API contracts
  (`/barcode`, `/generate`, `/formats`, `/types`, `/health`, `/ready`, the
  JSON error shape, response headers).
- Keep changes focused on the assigned task; avoid unrelated refactoring.
- Do not add dependencies, services (databases, caches, queues), frameworks
  or a UI without an identified requirement stated in the prompt.
- Treat `IMPORT/` as **read-only historical reference**. Never modify,
  delete or "clean up" anything under it.
- Do not commit or push unless the prompt explicitly instructs it.
- Never add credentials or secrets to the repository.

## 3. Documentation

Update the relevant documents in the same change whenever you affect:

| Change | Update |
|---|---|
| Architecture or module layout | `documentation/architecture.md` |
| Endpoints, parameters, formats, errors | `documentation/api-reference.md`, `README.md`, `documentation/user-guide.md` as relevant |
| Configuration variables | `documentation/deployment-guide.md`, `README.md`, `.env.example`, `compose.yaml` |
| Deployment / Docker | `documentation/deployment-guide.md`, `README.md` |
| Integration behaviour | `documentation/integration-guide.md` |
| Operational procedures | `documentation/management-guide.md` |

Documentation must describe actual behaviour; do not document planned or
hypothetical features as existing.

## 4. Testing

- Run the relevant tests: `pytest` (unit + API). For Docker changes also run
  `BARCODE_DOCKER_TESTS=1 pytest -m docker` and `docker compose config`. For
  changes under `src/barcode_service/dashboard/` also run
  `node --test tests/dashboard`.
- Add or update tests for any behaviour you change. Barcode tests must decode
  the generated image (zxing-cpp via the `decoder` fixture), not only check
  status codes.
- Report **actual** results (counts of passed/failed/skipped). Identify any
  test that could not be executed and why.
- Never claim success without execution evidence.

## 5. Mandatory prompt execution and response convention

This convention is a permanent repository requirement.

### 5.1 Execution command

When instructed to **`execute {the-prompt-file}.md`**, the agent MUST:

1. Locate the specified prompt in `./prompts/`.
2. Read the entire prompt before beginning implementation.
3. Execute the instructions contained in the prompt.
4. Create a response file in the same `./prompts/` directory.
5. Follow the exact response filename transformation below.
6. Record implementation results and validation evidence.
7. Create the response even if execution fails or is blocked.

The response file is a mandatory deliverable. A chat response alone does not
satisfy this requirement.

### 5.2 Response filename rule

**Remove the final `.md` extension from the prompt filename and replace it
with `.response.md`.**

`filename.md` → `filename.response.md`

Preserve the original filename exactly, including capitalization,
punctuation, task identifiers, version identifiers and any additional
periods. Only the final `.md` is replaced.

| Executed prompt | Required response |
|---|---|
| `BS-001.md` | `BS-001.response.md` |
| `BS-001-project-initialization.md` | `BS-001-project-initialization.response.md` |
| `API-02.validation.md` | `API-02.validation.response.md` |
| `Docker-R2.1.md` | `Docker-R2.1.response.md` |

Prohibited patterns: `BS-001.md.response.md`, `BS-001-response.md`,
`BS-001-results.md`, `responses/BS-001.response.md`, `requests/BS-001.md`.

Do not create `requests/` or `responses/` directories. Both prompt and
response live directly inside `./prompts/` (flat).

### 5.3 Mandatory response content

Every response file MUST contain:

1. Task identifier
2. Original prompt filename
3. Execution status (`COMPLETE`, `PARTIALLY COMPLETE`, `FAILED` or `BLOCKED`)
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

Clearly distinguish verified results, reported-but-unverified results,
assumptions and recommendations.

### 5.4 Failure and blocker handling

The response file MUST be created even when implementation fails, a
dependency or Docker is unavailable, tests fail, permissions block an
operation, or the task is only partially completed. Where practical, create
the response early and update it as work progresses. If writing the response
file itself is impossible, report the exact filesystem or permission
limitation in the chat response.

### 5.5 Completion requirement

**A prompt execution is not complete until its correctly named response file
exists in `./prompts/`.** Before finishing, verify that the file exists, the
filename is correct, it is directly inside `./prompts/`, and its content
reflects the actual execution results. This requirement supersedes any
conflicting convention.

### 5.6 Writing new prompts

Every future development prompt placed in `prompts/` must contain an
instruction equivalent to:

> You must write a complete task response to `./prompts/` using the executed
> prompt's filename. Remove the final `.md` extension and replace it with
> `.response.md`. The response must document changes made, design decisions,
> validation performed, actual results, unresolved issues, and final task
> status. Creating this correctly named response file is mandatory.

## 6. Skill usage

Inspect the relevant skill under `skills/` before performing a task it
covers:

| Task | Skill |
|---|---|
| Adding/changing symbologies, validation, rendering | `skills/barcode-development/` |
| Endpoints, parameters, error contract, OpenAPI | `skills/api-maintenance/` |
| Dockerfile, Compose, container validation | `skills/docker-deployment/` |
| Documentation and prompt/response records | `skills/documentation-maintenance/` |

Skills never override the safety, testing, documentation or prompt-response
requirements in this file.

## 7. Quick reference

```bash
# environment
python -m venv .venv && .venv/Scripts/activate   # or source .venv/bin/activate
pip install -r requirements-dev.txt && pip install -e .

# run
python -m barcode_service

# test
pytest
node --test tests/dashboard
BARCODE_DOCKER_TESTS=1 pytest -m docker
docker compose config --quiet
```

Key modules: `src/barcode_service/barcodes/registry.py` (format table),
`validation.py`, `gs1.py`, `linear.py`, `matrix.py`, `service.py`
(pipeline and limits); `api/routes.py`; `api/diagnostics.py` and
`diagnostics/collector.py` (read-only diagnostics); `middleware.py`
(caller identity, request accounting); `errors.py`; `config.py`.

Diagnostics are observability only: never add endpoints or dashboard
controls that modify barcode behaviour, configuration or recorded history.
