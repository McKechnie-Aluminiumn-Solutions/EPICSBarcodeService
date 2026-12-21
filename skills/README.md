# Project Skills

Reusable, project-specific instructions for coding agents. Each skill is a
directory with a `SKILL.md` entry point (YAML front matter with `name` and
`description`, followed by the instructions). Skills complement
[`AGENTS.md`](../AGENTS.md); they never override its safety, testing,
documentation or prompt-response requirements.

These are agent skills, not runtime application dependencies.

| Skill | Use when | Entry point |
|---|---|---|
| **barcode-development** | Adding or changing symbologies, validators, GS1 handling, rendering geometry, or fixing generation bugs in `src/barcode_service/barcodes/` | [barcode-development/SKILL.md](barcode-development/SKILL.md) |
| **api-maintenance** | Changing endpoints, parameters, headers, error contract, middleware or OpenAPI output in `src/barcode_service/api/`, `app.py`, `errors.py` | [api-maintenance/SKILL.md](api-maintenance/SKILL.md) |
| **docker-deployment** | Editing `Dockerfile`, `compose.yaml`, `.dockerignore`, `.env.example`, the health check, or validating a deployment | [docker-deployment/SKILL.md](docker-deployment/SKILL.md) |
| **documentation-maintenance** | Updating `documentation/`, `README.md`, `AGENTS.md`, `skills/`, or creating prompt/response files in `prompts/` | [documentation-maintenance/SKILL.md](documentation-maintenance/SKILL.md) |

## How agents should use them

1. Identify which area a task touches and read the matching `SKILL.md`
   before changing code.
2. Follow the validation steps in the skill and report real results.
3. Update the documentation the skill lists.
4. Write the mandatory `prompts/<prompt>.response.md` file (see
   `AGENTS.md` Section 5 and `documentation-maintenance`).

## Adding a skill

Create `skills/<kebab-name>/SKILL.md` with front matter:

```yaml
---
name: <kebab-name>
description: <one sentence: what it does and when to use it>
---
```

Keep it specific to this repository, avoid restating `AGENTS.md`, and add a
row to the table above. Do not create skills that duplicate an existing one.
