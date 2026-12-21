---
name: docker-deployment
description: Build, validate and maintain the EPICS Barcode Service container image, Compose configuration, health checks and deployment documentation with real execution evidence.
---

# Docker Deployment

Use this skill for changes to `Dockerfile`, `.dockerignore`, `compose.yaml`,
`.env.example`, `src/barcode_service/healthcheck.py`, or when a prompt asks
to verify deployment.

## Current design

- Multi-stage `Dockerfile`: builder installs `requirements.txt` (exact pins)
  and the package into `/opt/venv`; runtime is `python:3.13-slim` + that venv.
- Runs as `barcode` uid/gid 10001; exec-form `CMD ["python", "-m",
  "barcode_service"]` so Uvicorn is PID 1 and handles `SIGTERM`.
- `HEALTHCHECK` runs `python -m barcode_service.healthcheck` (stdlib HTTP GET
  on `/health` using `BARCODE_PORT`); no curl/wget in the image.
- `compose.yaml`: one service, `restart: unless-stopped`, published port
  `${BARCODE_PUBLISHED_PORT:-8099}:8000` (the established deployment uses
  host port 8099; do not change the mapping without instruction), read-only
  root fs with `/tmp`
  tmpfs, `cap_drop: ALL`, `no-new-privileges`, CPU/memory limits, json-file
  log rotation, `stop_grace_period: 15s`. No volumes (stateless).
- Configuration is only via `BARCODE_*` environment variables.

## Rules

- Keep the image non-root, free of secrets, and without persistent volumes.
- Pin new runtime dependencies in `requirements.txt`; the Dockerfile installs
  from it, not from `pyproject.toml` ranges.
- Prefer pure-Python wheels; if a system package becomes necessary, install
  it in the runtime stage with `apt-get install --no-install-recommends` and
  clean `/var/lib/apt/lists`.
- Any new environment variable must be added to `compose.yaml` (with a
  default), `.env.example`, `documentation/deployment-guide.md` and
  `README.md`.
- Do not add supporting services (Redis, databases, proxies) to
  `compose.yaml` without an explicit requirement.

## Mandatory validation (perform, do not assume)

```bash
docker compose config --quiet                 # Compose file is valid
docker build -t epics-barcode-service:test .  # image builds
BARCODE_DOCKER_TESTS=1 pytest -m docker       # build + run + healthy + decode + non-root + JSON logs
```

PowerShell: `$env:BARCODE_DOCKER_TESTS="1"; pytest -m docker`.

For Compose changes also run the lifecycle manually:

```bash
BARCODE_PUBLISHED_PORT=18080 docker compose up -d --build
docker compose ps                                    # wait for "(healthy)"
curl -fsS -o /tmp/t.png "http://localhost:18080/barcode?value=TEST&format=code128"
docker compose exec barcode id                       # uid=10001
docker compose stop && docker compose logs --tail 3  # "barcode service stopped"
docker compose down
```

Record in the prompt response: image size (`docker image ls`), time to
healthy, the decoded value of the fetched image, and the clean-shutdown log
lines. If Docker is unavailable, say so explicitly and limit claims to
`docker compose config` / static review.

## Documentation to update

`documentation/deployment-guide.md`, `documentation/management-guide.md`,
`README.md` (Docker sections), `.env.example`.

Finally write the prompt response file per `AGENTS.md` Section 5.
