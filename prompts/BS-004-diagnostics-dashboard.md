# BS-004: Read-Only Diagnostics Dashboard and Diagnostics API

## GitHub Copilot Agent Implementation Task

### 1. Objective

Extend the existing EPICS Barcode Service with a **read-only diagnostics screen in its web frontend** and a supporting **read-only diagnostics API**.

The screen must show:

1. Uptime.
2. Total serviced requests.
3. Successful requests.
4. Failed requests.
5. Request servicing rate.
6. A rolling 24-hour request-load graph.
7. A configurable list of the latest **X** transactions, showing API call, caller, timestamp, success/failure, and useful execution details.
8. Automatic refresh, controlled by a dropdown with **30 seconds, 1 minute, 5 minutes, and 10 minutes**; default **1 minute**.

This is **information-only**. No dashboard action may alter barcode requests, server configuration, diagnostics history, or runtime state. Do not introduce management or administrative controls.

### 2. Inspect first

Before implementing:

- Read `AGENTS.md`, `README.md`, applicable `skills/`, architecture, API, deployment, and management documentation.
- Review existing frontend, backend framework, API routes, logging, request middleware, authentication, deployment, and tests.
- Read completed BS-003 and BS-003.A responses if present; preserve their exact-dimension behavior.
- Establish whether the frontend already exists and how it is served. If none exists, add the smallest maintainable dashboard UI consistent with the existing application rather than introducing an unrelated frontend stack.
- Determine how client identity can actually be established and whether the service runs behind a reverse proxy.
- Document inspection findings and compatibility implications before editing.

Preserve `./IMPORT` unchanged. Preserve working barcode endpoints and Docker host/container port mapping `8099:8000`. Do not replace a running deployment without authorization.

### 3. Diagnostic data model and accounting

Instrument requests centrally, preferably in existing request middleware, rather than separately in each barcode endpoint. Avoid double counting.

For each recorded transaction, capture where available:

- UTC timestamp (and optionally completion timestamp).
- HTTP method and **route template/path without sensitive query values**.
- Sanitized API call description; do not record raw barcode payloads or query strings by default.
- Caller identifier: authenticated identity if available, otherwise trustworthy client IP; label the source (`authenticated`, `direct_ip`, `trusted_proxy_ip`, or `unknown`). Do not invent user identities.
- HTTP status code, success/failure classification, and duration in milliseconds.
- Correlation/request ID if already supported.

Use existing trusted-proxy configuration if present. **Never trust arbitrary `X-Forwarded-For` headers from untrusted clients.** Do not add authentication solely to populate a caller name. Document limitations of IP-based identification, NAT, and proxies.

Define and document the success/failure rule. Default recommendation: successful = HTTP status < 400; failed = HTTP status >= 400, including handled exceptions. Count a request exactly once at completion. Capture unhandled exceptions as failures even if a response cannot be sent.

Exclude diagnostics polling endpoints and dashboard asset requests from **barcode service workload counters and the load graph** so the dashboard does not inflate its own load. Clearly document which paths are included/excluded and keep the definitions consistent across cards, transaction list, and chart. Existing `/health` and `/ready` probes should also be excluded from workload statistics by default. Do not alter their behavior.

### 4. Configurable recent transaction history

- Provide an application configuration setting for retained recent transactions, e.g. `DIAGNOSTICS_HISTORY_LIMIT`, with a documented default of **100** and validated range **10 to 10,000** unless existing project conventions suggest a better bound.
- Retain only the most recent X transactions, ordered newest first, in a bounded thread-safe/concurrency-safe structure.
- Do not store full request bodies, secrets, credentials, raw barcode values, or sensitive query strings.
- Support a bounded API `limit` for display; it must not exceed the configured retention capacity.
- State explicitly whether the history is process-local and resets on restart. For a single-instance deployment, prefer in-memory storage initially; do not introduce a database merely for this feature.
- If multiple workers/replicas exist, inspect and document the implications. Do not claim process-local counters represent the whole deployment.

### 5. Performance counters and rolling load

Expose consistent snapshot data including:

- **Uptime:** elapsed time since this service process started, plus UTC start time.
- **Total requests:** counted workload requests since start.
- **Successful requests** and **failed requests**, with `total = successful + failed` for completed requests.
- **Request servicing rate:** explicitly define units and calculation. Provide a recent rolling rate in requests/second over the last 60 seconds (or an equivalent documented window), and optionally lifetime average; avoid divide-by-zero errors.
- **Rolling 24-hour load:** timestamped time buckets covering the preceding 24 hours. Prefer 5-minute buckets (288 buckets) with request counts, success counts, and failure counts. Keep bucket boundaries and UTC timestamps consistent; remove expired buckets as time advances.

The chart must represent actual captured activity, not synthetic or estimated data. If the process has been running for less than 24 hours, show earlier periods as zero/no recorded data and label that the available history starts at process startup. No persistence is required unless the existing application already has an appropriate store. Ensure bounded memory and safe concurrent updates; use a monotonic clock for uptime where practical.

### 6. Read-only diagnostics API

Use existing route conventions; suggested endpoints only if no equivalent exists:

- `GET /api/diagnostics/summary`: uptime, counters, rates, collection scope, start time, snapshot timestamp.
- `GET /api/diagnostics/transactions?limit=100`: recent sanitized transaction records.
- `GET /api/diagnostics/load?hours=24`: rolling load buckets.

Alternatively, a single snapshot endpoint is acceptable if it reduces client complexity and maintains a coherent snapshot.

Requirements:

- GET only; no mutation endpoints.
- JSON schema and examples documented in `documentation/api-reference.md`.
- Proper validation, errors, and consistent UTC timestamps.
- Snapshot reads must not materially block request handling.
- Avoid exposing sensitive operational information publicly. Inspect the existing deployment trust boundary and authentication conventions. Reuse existing authorization where available. If diagnostics would otherwise be exposed to untrusted networks, propose a compatible access restriction and report any unresolved decision before publishing sensitive caller details. Do not silently assume localhost-only access because Docker publishes port 8099.
- No raw query values or credentials in responses.

### 7. Dashboard UI

Add a clearly labeled **Diagnostics** screen/route to the existing frontend navigation. If there is no existing frontend, implement a minimal read-only dashboard using the existing web stack and document how it is reached.

Display:

**Summary cards**
- Uptime (human readable).
- Total requests.
- Successful requests.
- Failed requests.
- Current servicing rate (requests/sec, labeled window).

**Rolling load graph**
- Rolling 24 hours, with a clear time axis in the viewer's local time and UTC-based data handling.
- Requests per 5-minute bucket, with success/failure distinction where practical.
- Responsive, accessible labels and an empty-data state.
- Avoid a heavyweight chart dependency if existing UI tools suffice.

**Recent transactions**
- Newest first; timestamp, method/route, caller/source, status, outcome, and duration.
- Configured retention and current displayed count clearly labeled.
- Responsive table/list, readable status labels, and an empty state.
- No ability to edit, delete, replay, or rerun a transaction.

**Polling**
- Dropdown choices: **30 sec**, **1 min**, **5 min**, **10 min**.
- Default selection: **1 min** on page load.
- Fetch immediately on opening the screen, then at the selected interval.
- Changing the selection reschedules polling without duplicate timers or overlapping requests.
- Cancel timers/in-flight requests when navigating away or unmounting.
- Do not refresh while a previous request is still in flight; handle slow networks gracefully.
- Show last successful refresh time and a non-disruptive stale/error state when the API is unavailable.
- No automatic page reload; update dashboard data in place.
- Do not add an editable server-side polling configuration; this is a local display preference.

### 8. Testing and validation

Add tests for:

1. Correct counting of successful and failed barcode API calls, including 4xx, 5xx, and exceptions.
2. Exactly-once accounting under concurrent requests.
3. Exclusion of diagnostics, frontend assets, and health/readiness probes from workload counts.
4. Retention cap, ordering, limit validation, and concurrent access.
5. Sanitization of query values, credentials, and caller metadata.
6. Trusted vs untrusted proxy identity handling.
7. Uptime and request-rate calculations, including zero traffic and time-window expiry.
8. Rolling 24-hour bucket boundaries, rollover, and restart behavior using a controlled clock where feasible.
9. Read-only API response shape, authorization if applicable, and error handling.
10. Dashboard rendering, graph data, empty/error states, dropdown defaults/options, timer changes, cleanup, and non-overlapping polling.
11. Regression tests for barcode generation and exact width/height behavior from BS-003/BS-003.A.

Run relevant backend/frontend tests and builds. Validate Docker image/configuration where possible without disturbing the live container. Report actual commands, results, and unexecuted tests; do not claim a browser or Docker validation was performed unless it was.

### 9. Documentation

Update as applicable:

- `README.md`: diagnostics purpose, dashboard URL, configuration, and documentation links.
- `documentation/architecture.md`: request instrumentation, retention, concurrency, time buckets, scope, and restart semantics.
- `documentation/api-reference.md`: read-only endpoints, response examples, filtering, status classification, and access rules.
- `documentation/user-guide.md`: screen navigation, cards, transaction table, graph, refresh dropdown, and interpretation.
- `documentation/integration-guide.md`: any relevant monitoring consumers, with safe access guidance.
- `documentation/deployment-guide.md`: retention configuration, Docker environment setup, and access restrictions.
- `documentation/management-guide.md`: metric definitions, troubleshooting, data retention/reset behavior, and privacy/security considerations.

All docs must reflect actual implemented behavior.

### 10. Scope and operational restrictions

This is an **observability-only** feature. Do not add admin actions, controls that modify the service, external telemetry vendors, a database, or persistent log storage without a demonstrated need and separate approval. Avoid performance regressions in barcode generation. Preserve the existing API, Docker ports, and `./IMPORT`.

### 11. Mandatory prompt response

Write the report directly to:

`prompts/BS-004-diagnostics-dashboard.response.md`

Apply the exact naming rule: replace only the final `.md` in the executed prompt filename with `.response.md`. Never create `filename.md.response.md` or a separate response directory.

Include: inspection findings; implemented routes and UI; counter and caller definitions; retention and rolling-window behavior; files created/changed; configuration; tests and actual results; security/access decisions; deployment validation; known limitations; unresolved blockers; final status (COMPLETE / PARTIALLY COMPLETE / FAILED / BLOCKED). Write the report even on partial or blocked execution.

### 12. Authorization and acceptance criteria

Proceed with inspection, narrowly scoped implementation, documentation, and tests. If a material access-control or architectural conflict cannot be safely resolved from existing conventions, document it and seek a decision rather than exposing sensitive data or redesigning the application.

Accept only when:

- Read-only diagnostics dashboard and API exist.
- Recent transactions show sanitized call, trustworthy caller identification or explicit unknown, timestamp, and outcome.
- Retention is configurable and bounded.
- Uptime, total, success, failure, and servicing rate are correctly defined and displayed.
- A rolling 24-hour load graph uses real recorded activity.
- Polling dropdown offers 30 sec / 1 min / 5 min / 10 min, defaults to 1 min, and updates without overlapping polls.
- Diagnostics traffic does not distort barcode workload metrics.
- Relevant tests pass or limitations are explicitly recorded.
- Documentation is updated.
- The mandatory response file is created.
