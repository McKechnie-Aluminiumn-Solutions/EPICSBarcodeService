# Management Guide

Day-to-day operation of a deployed EPICS Barcode Service. Commands assume the
Compose deployment from the [deployment guide](deployment-guide.md); `docker`
equivalents are shown where they differ.

## Starting and stopping

```bash
docker compose up -d            # start (builds if no image exists)
docker compose stop             # graceful stop (SIGTERM, up to 15 s), keeps container
docker compose start            # start a stopped container
docker compose down             # stop and remove container + network (image kept)
docker compose restart          # stop + start
```

Local (non-Docker): run `python -m barcode_service`; stop with CTRL+C or
SIGTERM. In-flight requests complete within `BARCODE_GRACEFUL_TIMEOUT`
seconds.

A stop normally completes in about one second; the logs end with
`barcode service stopped` and `Finished server process`.

## Restart procedures

| Situation | Action |
|---|---|
| Configuration change (`.env` or environment) | `docker compose up -d` (recreates only if config changed) |
| New image | `docker compose up -d --build` or pull then `up -d` |
| Suspected hang | `docker compose restart`; collect `docker compose logs --since 10m` first |
| Host reboot | Nothing - `restart: unless-stopped` brings it back |

## Viewing logs

```bash
docker compose logs -f barcode               # follow
docker compose logs --since 1h barcode       # last hour
docker compose logs --no-log-prefix barcode | jq 'select(.status >= 400)'   # errors only (JSON format)
```

Each request produces one line. In JSON format (default in the image):

```json
{"time":"2026-12-21T00:56:40.123456+00:00","level":"INFO","logger":"barcode_service.access",
 "message":"request completed","request_id":"3f9c...","method":"GET","path":"/barcode",
 "status":200,"duration_ms":4.2}
```

Query strings are logged only at `DEBUG` level to avoid recording encoded
values routinely. Unhandled errors are logged at `ERROR` with a stack trace
and the same `request_id` that the caller received.

Log rotation is configured in `compose.yaml` (5 files x 10 MB). For
centralised logging point the Docker logging driver at your collector; the
service only writes to stdout.

## Health monitoring

| Probe | Use | Healthy response |
|---|---|---|
| `GET /health` | Liveness (is the process serving?) | `200 {"status":"ok",...}` |
| `GET /ready` | Readiness (can it render?) | `200 {"status":"ready",...}`; `503` otherwise |
| `docker inspect --format '{{.State.Health.Status}}' epics-barcode-service` | Container health | `healthy` |

For an external monitor, poll `/health` every 30-60 s and alert on non-200 or
latency above 1 s. Optionally render a known barcode periodically and compare
its size (`X-Image-Width`/`X-Image-Height`) with the expected value.

Key metrics available from the access log: request rate, 4xx rate (client
input quality), 5xx rate (should be zero), `duration_ms` percentiles (normally
< 20 ms).

## Configuration management

- All configuration is via `BARCODE_*` environment variables; see the
  deployment guide for the list.
- Keep deployment values in `.env` next to `compose.yaml` (start from
  `.env.example`); `.env` is git-ignored.
- Changes require a container recreate (`docker compose up -d`).
- The effective settings are logged at `DEBUG` level at startup
  (`effective settings`), which is a convenient way to confirm what a
  container is running with.
- The service has no secrets; do not add credentials to `.env`.

## Container maintenance

```bash
docker compose ps                         # status + health
docker stats epics-barcode-service        # live CPU / memory
docker compose exec barcode id            # uid=10001(barcode)
docker image ls epics-barcode-service     # local tags
docker image prune                        # remove dangling images after upgrades
```

The container filesystem is read-only; there is nothing to clean inside it.

## Image updates

1. Update dependency pins in `requirements.txt` (and ranges in
   `pyproject.toml` if needed), bump `version` in `pyproject.toml` and
   `src/barcode_service/__init__.py`.
2. Run the test suite locally (`pytest`), then the Docker tests
   (`BARCODE_DOCKER_TESTS=1 pytest -m docker`).
3. Build and tag: `docker build -t epics-barcode-service:<version> .`
4. Deploy per the upgrade procedure; keep the previous tag for rollback.

Rebuild periodically even without code changes so the `python:3.13-slim` base
picks up OS security updates.

## Operational troubleshooting

| Symptom | Check | Resolution |
|---|---|---|
| Many 400s in logs | `error.code` distribution in responses; talk to the integrating team | Usually bad input (wrong check digits, lowercase Code 39). Not a service fault |
| Any 500 | Log line with `unhandled error` and stack trace | Report with `request_id`; restart is not usually needed |
| High CPU | `docker stats`; access-log rate and `scale`/`height` usage | Lower `BARCODE_MAX_SCALE`/`BARCODE_MAX_IMAGE_PIXELS`; add `BARCODE_WORKERS`; add a caching proxy |
| Memory near limit | `docker stats` | Memory use is per-request and transient; raise `BARCODE_MEMORY_LIMIT` if large images are legitimate |
| Slow responses | `duration_ms` in logs vs network latency | Rendering is < 20 ms; investigate network/proxy if higher |
| Health flapping | Host overloaded, health timeout 5 s exceeded | Increase CPU limit or workers |

## Resource considerations

- Typical request: 2-10 ms CPU, < 5 MB transient memory. One CPU handles
  hundreds of requests per second.
- Worst case is bounded by `BARCODE_MAX_IMAGE_PIXELS` (default 25 MP, around
  25 MB for an 8-bit image) and `BARCODE_MAX_VALUE_LENGTH`.
- The default Compose limits (1 CPU, 256 MB) suit a single internal consumer
  base. Increase `BARCODE_WORKERS` (and CPU limit) before scaling out.
- Because output is deterministic, an HTTP cache (reverse proxy, CDN) in
  front of the service removes repeat work entirely.

## Security considerations

- **No authentication**: deploy only on trusted networks or behind an
  authenticating proxy (see the trust-boundary note in the deployment guide).
- **Read-only service**: no endpoint changes state; no filesystem writes.
- **Hardened container**: non-root uid 10001, read-only root filesystem,
  all capabilities dropped, `no-new-privileges`, resource limits.
- **Input limits** protect against oversized requests; error messages never
  include stack traces or internal paths.
- **Dependencies** are pinned exactly in `requirements.txt`; review and
  update them regularly (e.g. `pip list --outdated` inside the venv) and
  rebuild.
- **Docs endpoint**: `/docs` exposes the API schema. Disable with
  `BARCODE_DOCS_ENABLED=false` if you prefer not to publish it.
- **Logs** contain request paths and, at `DEBUG`, query strings (i.e. the
  encoded values). Keep `INFO` in production if values are sensitive.
