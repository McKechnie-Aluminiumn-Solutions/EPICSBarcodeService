# BS-004 Response: Read-Only Diagnostics Dashboard and Diagnostics API

| Field | Value |
|---|---|
| Task identifier | BS-004 |
| Original prompt filename | `prompts/BS-004-diagnostics-dashboard.md` |
| Response filename | `prompts/BS-004-diagnostics-dashboard.response.md` |
| Execution date | 2026-12-22 |
| Executed by | GitHub Copilot (coding agent) |
| **Execution status** | **COMPLETE** |

Legend: **[VERIFIED]** executed in this session with evidence below;
**[ASSUMPTION]** not verified; **[RECOMMENDATION]** suggested follow-up.

---

## 1. Inspection findings (before editing) [VERIFIED]

| Area | Finding | Implication |
|---|---|---|
| Frontend | None existed. `/` returns a JSON service descriptor; `/docs` is Swagger UI. | Added the smallest maintainable UI consistent with the stack: three static files (HTML/CSS/vanilla JS, no build step, no chart library) packaged inside `barcode_service` and served by explicit FastAPI routes. |
| Request middleware | `RequestContextMiddleware` (pure ASGI) already wraps every request, assigns `X-Request-ID` and logs once at completion in a `finally` block. | Natural single instrumentation point; no per-endpoint counting needed and no double counting. |
| Authentication | None anywhere; documented trust boundary = internal network / authenticating reverse proxy. | No `authenticated` caller source can exist; IP is the only identity. Diagnostics inherit the same trust model with an optional network allow-list (see §7). |
| Proxy handling | Uvicorn ran with `proxy_headers=True` and the default `forwarded_allow_ips=127.0.0.1`. Inside Docker the peer is never 127.0.0.1, so `X-Forwarded-For` was effectively never applied, and uvicorn's rewrite would have hidden the original peer from any later check. | Replaced with an explicit `BARCODE_TRUSTED_PROXIES` setting evaluated in the middleware (uvicorn `proxy_headers=False`). Default remains `127.0.0.1`, so behaviour outside a proxy is unchanged. |
| Error handling | All errors go through `error_response()`; unhandled exceptions are turned into a masked 500 by the outermost Starlette handler, which runs *after* the middleware's `finally`. | Error codes are placed on `scope["state"]`; unhandled exceptions are classified by the middleware itself before re-raising. |
| Workers | `BARCODE_WORKERS` (default 1) can start several Uvicorn processes with no shared state. | Diagnostics are process-local; documented, and `process_id`/`scope` are reported. |
| Output types | PNG only; no SVG. | No vector considerations. |
| BS-003 / BS-003.A | Exact `width`/`height` contract enforced in `generate_barcode()` with 184 dedicated tests. | Untouched; regression suites pass unchanged and exact-size tests were added inside the instrumented app. |
| Deployment | Compose `8099:8000`; a container built from BS-003 has been running on 8099 for ~16 h. | Mapping preserved; the live container was **not** replaced (per Section 7). |
| Test tooling | pytest; Starlette `TestClient` accepts a `client` address (needed for IP tests); Node 26 available. | Python tests for collector/API/middleware; a small `node --test` suite for the dashboard's polling/formatting/chart logic. |

## 2. Implemented routes and UI [VERIFIED]

| Route | Method | Purpose |
|---|---|---|
| `/diagnostics` | GET | Dashboard page (HTML, `Cache-Control: no-store`) |
| `/static/diagnostics.css`, `/static/diagnostics.js` | GET | Dashboard assets; any other `/static/*` name is 404 |
| `/api/diagnostics/summary` | GET | Uptime, start time, counters, rates, history capacity, classification rule, exclusion lists, `process_id`, `scope` |
| `/api/diagnostics/transactions?limit=N` | GET | Newest-first sanitized transactions; `limit` capped at the configured history limit; `0`/negative/non-integer -> `400 invalid_parameter` |
| `/api/diagnostics/load?hours=H` | GET | `H x 12` five-minute buckets (288 for 24 h), oldest first, UTC-aligned; `hours` outside 1-24 -> `400` |

All diagnostics routes are GET-only (POST/PUT/PATCH/DELETE -> 405), carry
the network guard dependency, appear in OpenAPI (except the page/assets) and
are linked from the `/` descriptor. `BARCODE_DIAGNOSTICS_ENABLED=false`
removes them (404).

**Dashboard** (`src/barcode_service/dashboard/`): top bar with
Diagnostics / API docs / Service info links; summary cards (uptime + start
time, total, successful, failed, rate with window label and lifetime
average); rolling 24 h stacked bar chart (inline SVG built in JS, success
green / failed red, local-time axis labels, tooltips with exact counts,
dashed marker at process start, empty-data message); recent transactions
table (time, method+path, caller + source, status, outcome badge, duration,
details) with "showing N of M retained" caption and empty state; refresh
dropdown **30 seconds / 1 minute / 5 minutes / 10 minutes**, default
**1 minute** (`selected` in HTML and set again by JS); status badge
(Loading / Refreshing / Live / Stale / Unavailable) and "Last successful
refresh" time; footer stating the scope. No buttons, forms or inputs other
than the dropdown; no page reloads.

**Polling** (`createPoller` in `diagnostics.js`): fetches immediately on
mount, then schedules the next tick only after the previous run completes
(so requests never overlap, even on a slow network); changing the dropdown
replaces the pending timer with one of the new interval (or applies on
completion if a run is in flight); `pagehide`/`beforeunload` stop the timer
and abort the in-flight fetch via `AbortController`; failed refreshes keep
the last good data and show Stale.

## 3. Counter and caller definitions

| Item | Definition |
|---|---|
| Workload request | Everything except `/health`, `/ready`, `/docs*`, `/redoc`, `/openapi.json`, `/diagnostics`, `/static/*`, `/api/diagnostics/*` (`is_workload_path()`); `/barcode`, `/generate`, `/formats`, `/types`, `/` and unknown paths are counted. Applies identically to counters, transaction list and load buckets. |
| Successful / failed | Final status `< 400` / `>= 400`; unhandled exceptions are recorded as 500 with `detail.error = internal_error`. `total = successful + failed`. |
| Counted when | Once, at completion, in `RequestContextMiddleware`'s `finally`; `HEAD` requests included. |
| Uptime | `time.monotonic()` delta since collector creation; `started_at` UTC wall clock. |
| Servicing rate | `recent_per_second` = workload completions in the last 60 s / `min(60, max(uptime, 1))`; `lifetime_per_second` = total / uptime (0 when uptime is 0). No division by zero. |
| Rolling load | Dict of 5-minute UTC-aligned buckets (`epoch - epoch % 300`) with total/success/failed; buckets older than 24 h are pruned on each record; API fills missing buckets with zeros and reports `history_start`. |
| Caller `id`/`source` | `direct_ip` = TCP peer; `trusted_proxy_ip` = right-most `X-Forwarded-For` hop that is not a trusted proxy, only when the peer is in `BARCODE_TRUSTED_PROXIES`; `unknown` = no peer, non-IP peer, or malformed forwarded chain. Forwarded headers from untrusted peers are ignored. `X-Forwarded-Proto` is applied under the same condition. No identities are invented. |
| Transaction fields | `timestamp` (completion, UTC), `method`, `path` (route path only - query strings are never read into the record), `status`, `success`, `duration_ms`, `caller`, `request_id`, `detail` (`format`, `width`, `height` copied from response headers, or `error` code). No bodies, headers, barcode values or credentials. |

## 4. Retention and rolling-window behaviour

- `BARCODE_DIAGNOSTICS_HISTORY_LIMIT` (default **100**, validated **10-10,000**)
  sizes a `collections.deque(maxlen=...)`; newest first; API `limit` is
  capped at this value.
- One `threading.Lock` guards all updates and snapshot reads; critical
  sections are O(#buckets); `transactions()` copies at most the retained
  slice.
- Memory is bounded: deque (<= limit), <= 289 load buckets, <= 61
  per-second rate counters, three integers.
- **Process-local**: resets on restart; with `BARCODE_WORKERS > 1` each
  worker reports only its own requests (`process_id` and
  `scope: "process-local"` in the summary). Documented in the API
  reference, deployment and management guides. No database or persistence
  introduced.

## 5. Files created and modified

**Created**

| File | Purpose |
|---|---|
| `src/barcode_service/diagnostics/__init__.py`, `collector.py` | `DiagnosticsCollector`, `Caller`, `Transaction`, `is_workload_path()`; injectable monotonic/wall clocks |
| `src/barcode_service/api/diagnostics.py` | JSON endpoints, page/asset routes, `require_diagnostics_access`, `configure_diagnostics()` |
| `src/barcode_service/dashboard/__init__.py`, `index.html`, `diagnostics.css`, `diagnostics.js` | Dashboard (287 lines of JS, UMD-style so Node can import the helpers) |
| `tests/unit/test_diagnostics_collector.py` | 32 collector tests with a fake clock |
| `tests/api/test_diagnostics_api.py` | 26 middleware/API/access/page tests |
| `tests/dashboard/poller.test.js` | 9 Node tests (poller, formatting, chart) |
| `prompts/BS-004-diagnostics-dashboard.response.md` | This file |

**Modified**

| File | Change |
|---|---|
| `src/barcode_service/middleware.py` | Caller resolution (`resolve_caller`, `parse_networks`, `ip_in_networks`), `X-Forwarded-Proto` for trusted proxies, scope state (`request_id`, `caller`), detail capture from response headers, exactly-once `collector.record()` for workload paths, unhandled-exception classification, `client` in access log |
| `src/barcode_service/config.py` | `trusted_proxies` (default `127.0.0.1`), `diagnostics_enabled` (true), `diagnostics_history_limit` (100, 10-10000), `diagnostics_allowed_networks` (empty); CIDR validation; CSV parsing for the new tuple fields |
| `src/barcode_service/errors.py` | `error_response()` stores the error code on `scope["state"]`; 403 -> `forbidden` |
| `src/barcode_service/app.py` | Wires collector and allow-list into app state and middleware; includes the diagnostics router when enabled; `/` descriptor lists `/diagnostics` |
| `src/barcode_service/__main__.py` | `proxy_headers=False` (handled by the middleware) |
| `src/barcode_service/api/schemas.py` | Pydantic models for the three JSON responses |
| `pyproject.toml` | `package-data` for the dashboard files (so the Docker image contains them) |
| `tests/conftest.py` | Shared client now connects from `10.0.0.5` so caller identity is a real IP |
| `tests/docker/test_container.py` | New `test_container_serves_diagnostics` |
| `README.md`, `AGENTS.md`, `documentation/{api-reference,architecture,user-guide,integration-guide,deployment-guide,management-guide}.md`, `skills/api-maintenance/SKILL.md`, `prompts/README.md` | Documentation (see §10) |

Not modified: `compose.yaml`, `Dockerfile`, `.dockerignore`, `.env.example`,
`IMPORT/` [VERIFIED: `git status` clean for IMPORT], barcode generation code
under `barcodes/`.

## 6. Configuration

| Variable | Default | Notes |
|---|---|---|
| `BARCODE_DIAGNOSTICS_ENABLED` | `true` | `false` removes the routes; accounting still runs in memory |
| `BARCODE_DIAGNOSTICS_HISTORY_LIMIT` | `100` | 10-10000, startup error otherwise |
| `BARCODE_DIAGNOSTICS_ALLOWED_NETWORKS` | empty (any client) | Comma-separated IPs/CIDRs; others get `403 forbidden` on dashboard, assets and API |
| `BARCODE_TRUSTED_PROXIES` | `127.0.0.1` | Comma-separated IPs/CIDRs whose `X-Forwarded-*` headers are honoured |

No server-side polling setting was added; the refresh interval is a client
display preference only.

## 7. Security and access decisions

- The service has no authentication, and the prompt forbids adding it just
  to name callers. The diagnostics endpoints therefore follow the existing,
  documented trust model (internal network or authenticating proxy) and are
  readable by any client by default. Because they reveal caller IPs and
  timings, an **additive restriction** was implemented
  (`BARCODE_DIAGNOSTICS_ALLOWED_NETWORKS`) plus a kill switch
  (`BARCODE_DIAGNOSTICS_ENABLED`). The guard evaluates the *resolved* caller,
  so it also works behind a trusted proxy and cannot be bypassed by a spoofed
  `X-Forwarded-For` from an untrusted peer [VERIFIED by tests].
- **Operator decision (2026-12-22)**: the repository owner confirmed there is
  no current need for authentication on the read-only diagnostics view. The
  permissive default (any client that can reach the service may read
  diagnostics) is therefore the accepted configuration;
  `BARCODE_DIAGNOSTICS_ALLOWED_NETWORKS` and `BARCODE_DIAGNOSTICS_ENABLED`
  remain available should the exposure change.
- No raw query strings, barcode values, bodies, headers or credentials are
  stored or returned [VERIFIED: test injects a secret value, an extra `token`
  query parameter and an `Authorization` header and asserts none appear].
- Dashboard JS escapes all server-provided strings before inserting HTML.
- `/static/{name}` serves only the two whitelisted asset names (no path
  traversal surface).

## 8. Tests and actual results [VERIFIED]

Commands (Windows, Python 3.13.9, pytest 9.2.0, Node 26.14):

```
.\.venv\Scripts\python.exe -m pytest -q -W error::UserWarning -W error::DeprecationWarning
  -> 387 passed, 6 skipped (Docker) in 1.69 s
$env:BARCODE_DOCKER_TESTS="1"; pytest -q -m docker
  -> 6 passed in 14.99 s   (earlier full run with Docker: 392 passed, before the 6th container test was added)
node --test tests/dashboard
  -> 9 passed, 0 failed
docker compose config --quiet
  -> exit 0
```

Coverage against prompt Section 8:

| # | Requirement | Tests |
|---|---|---|
| 1 | 2xx/4xx/5xx/exception counting | `test_counts_2xx_4xx_5xx_and_exceptions_once` (200, 400, 404, 405, 500 from a raised `RuntimeError`, details incl. `internal_error`), collector `test_counts_success_and_failure_exactly_once` |
| 2 | Exactly-once under concurrency | `test_exactly_once_under_concurrent_requests` (120 HTTP requests, 8 threads: 80/40 split exact, buckets sum 120), collector `test_concurrent_recording_counts_exactly_once` (4,000 records, 8 threads) |
| 3 | Exclusions | `test_probes_docs_diagnostics_and_assets_are_excluded_from_workload` (11 excluded paths leave counters at 0; `/` and 404 count), `test_workload_classification` (16 paths) |
| 4 | Retention/order/limit/concurrency | `test_retention_cap_and_newest_first_order`, `test_transactions_limit_is_capped_and_validated`, `test_transactions_limit_must_be_positive`, concurrency tests above |
| 5 | Sanitisation | `test_transactions_never_contain_query_values_or_credentials`, `test_transaction_record_shape_and_detail_copy` |
| 6 | Trusted vs untrusted proxy | `test_direct_client_ip_is_recorded_and_forwarded_header_ignored`, `test_trusted_proxy_forwarded_for_is_resolved_rightmost_untrusted` (chain skipping trusted hops, proxy without header, garbage -> unknown), `test_forwarded_proto_only_honoured_from_trusted_proxy`, `test_non_ip_peer_is_unknown`, allow-list evaluated on forwarded address |
| 7 | Uptime/rate incl. zero traffic and expiry | `test_zero_traffic_summary_has_no_division_errors`, `test_uptime_uses_monotonic_clock_and_reports_start_time`, `test_recent_rate_window_expires`, `test_recent_rate_divisor_is_capped_by_uptime` |
| 8 | 24 h buckets, rollover, restart (controlled clock) | `test_load_buckets_align_to_utc_five_minutes_and_cover_window`, `test_load_hours_window_and_validation`, `test_expired_buckets_roll_off_after_24_hours`, `test_restart_semantics_are_process_local` |
| 9 | API shape, authorization, errors | `test_summary_shape`, `test_load_validation`, `test_diagnostics_endpoints_are_read_only`, `test_network_allow_list` (403 on all five routes, barcode still served), `test_diagnostics_can_be_disabled`, `test_root_descriptor_and_openapi_list_diagnostics`, settings tests (valid/invalid env) |
| 10 | Dashboard | Server side: `test_dashboard_page_structure` (exact four options, 1 minute selected, required element ids, nav, no buttons/forms/inputs), `test_dashboard_assets_served_with_types`. Node: immediate fetch, timer only after completion, no overlap during a long request, interval change replaces timer (no duplicates) and applies after in-flight completion, failed refresh reschedules, stop cancels timer + aborts fetch + start idempotent, `formatUptime`, caller/detail formatting, chart renders real buckets/escapes/marks process start/empty -> no chart. Browser: see §9. |
| 11 | BS-003/BS-003.A regression | All 184 existing dimension/width tests unchanged and passing; `test_head_and_legacy_routes_are_counted_and_images_unchanged` re-asserts 363 x 50 (legacy) and 300 x 50 inside the instrumented app |

Failures during development (all fixed): string-annotation resolution in a
test (`from __future__ import annotations`), a wrong width expectation
(231 vs 363 px), and a real finding - unhandled exceptions initially lacked
`detail.error` because the outer 500 handler runs after the middleware;
fixed by classifying in the middleware's `except` clause.

**Not executed / limitations**: no automated browser test (no Playwright in
the project); stale/unavailable badge states are covered by Node tests of the
poller plus code review, not by a browser run; no load test of lock
contention beyond the 8-thread tests; multi-worker behaviour documented but
not exercised with `BARCODE_WORKERS>1`.

## 9. Deployment validation and operational restrictions [VERIFIED]

- Docker suite built a fresh image from the working tree (package data for
  the dashboard included via `pyproject.toml`), ran it as the isolated
  container `epics-barcode-service-test` on a random localhost port, and
  verified: non-root uid, `/health`/`/ready`, Code 128 + QR decode,
  300 x 50 exact width/height, a 400 case, JSON logs, **and**
  `/diagnostics` HTML + `/api/diagnostics/summary` counters consistent with
  the requests the suite had issued + sanitized transaction paths. Container
  stopped by the fixture; none left running.
- `docker compose config --quiet` passes; `compose.yaml` and the `8099:8000`
  mapping are unchanged.
- **Live container on 8099 was not stopped, recreated or replaced.** It
  still runs the BS-003 build: `GET :8099/api/diagnostics/summary` -> 404
  [VERIFIED]. Rolling out BS-004 requires authorisation to run
  `docker compose up -d --build` (consider setting
  `BARCODE_DIAGNOSTICS_ALLOWED_NETWORKS` at the same time, §7).
- **Browser validation**: a scratch server (`python -m barcode_service`,
  port 8777, local machine) was started, 16 workload requests issued (13
  success, 3 failed), and `http://127.0.0.1:8777/diagnostics` opened in the
  integrated browser. Observed: nav with Diagnostics current; dropdown
  options 30 seconds / 1 minute (selected) / 5 minutes / 10 minutes; badge
  "Live"; "Last successful refresh" time; cards Uptime 25 s, Total 16,
  Successful 13, Failed 3, rate 0.63/s with "last 60 s" label; chart with a
  stacked green/red bar in the current bucket, local-time axis, process-start
  marker and "16 requests in window · 5-minute buckets · history starts ..."
  note; table "showing 16 of 100 retained" with `GET /barcode`,
  `127.0.0.1 (direct)`, status, outcome badges, durations and details such
  as `format=code128 · 300x50 px` / `error=invalid_value`. Screenshot
  captured in the session. The scratch server was then stopped.

## 10. Documentation changes

| File | Content |
|---|---|
| `README.md` | Feature bullet, "Diagnostics dashboard" section (URL, contents, scope, access), config rows, structure, test commands incl. `node --test` |
| `documentation/api-reference.md` | Endpoint table rows; full "Diagnostics (read-only)" section: scope/definitions table, access, three endpoints with JSON examples and parameter rules, page/assets; 403 error row; "Forwarded headers" section |
| `documentation/architecture.md` | Overview diagram, source layout, request processing, new "Diagnostics" and "Client identity and forwarded headers" sections (instrumentation point, retention, concurrency, buckets, scope, restart semantics, dashboard design) |
| `documentation/user-guide.md` | "Diagnostics screen" section: navigation, cards, graph, transactions table, auto-refresh behaviour and badge states, what is counted |
| `documentation/integration-guide.md` | "Monitoring consumers" section with safe-access guidance; request-id note |
| `documentation/deployment-guide.md` | Four new variables, reverse-proxy/trusted-proxy instructions with Docker caveat, "Diagnostics access" options |
| `documentation/management-guide.md` | "Diagnostics dashboard and metrics": metric definitions, workload scope, retention/reset, caller identification, troubleshooting table, privacy/security |
| `AGENTS.md`, `skills/api-maintenance/SKILL.md`, `prompts/README.md` | Test commands, diagnostics accounting rules, observability-only rule, history row |

## 11. Known limitations, unresolved blockers, next steps

Known limitations:

- Process-local, in-memory data; lost on restart; per-worker when
  `BARCODE_WORKERS>1`.
- Caller identity is an IP address only; behind NAT/load balancers/untrusted
  proxies many users share one address; inside Docker the peer address
  depends on the Docker network (Docker Desktop shows the bridge gateway).
  No user names (no authentication).
- The rate card is a 60-second trailing window; bursts shorter than that are
  smoothed.
- No automated browser-level test; dashboard logic is tested in Node and the
  page structure in pytest, plus one manual browser session.

No blockers.

Next steps [RECOMMENDATION]:

1. Authorise `docker compose up -d --build` to deploy BS-004 to 8099 (open
   diagnostics access confirmed as acceptable; no allow-list needed).
2. If a reverse proxy fronts the service, set `BARCODE_TRUSTED_PROXIES` to
   its address so the caller column shows end clients.
3. Commit the working tree (BS-004 changes are uncommitted; nothing was
   committed per the prompt).
4. Optional later work: Playwright smoke test for the dashboard; an
   aggregate view across workers if `BARCODE_WORKERS>1` is ever used.

## 12. Final status

**COMPLETE.** `prompts/BS-004-diagnostics-dashboard.response.md` written
directly in `./prompts/` by replacing only the final `.md` of the executed
prompt filename.
