// Dashboard behaviour tests for the pure helpers in diagnostics.js.
// Run with:  node --test tests/dashboard
"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");

const dash = require(path.join(__dirname, "..", "..", "src", "barcode_service", "dashboard", "diagnostics.js"));

// Minimal deterministic timer scheduler.
function fakeTimers() {
  let now = 0;
  let seq = 0;
  const pending = new Map();
  return {
    setTimeout(fn, ms) { const id = ++seq; pending.set(id, { at: now + ms, fn }); return id; },
    clearTimeout(id) { pending.delete(id); },
    advance(ms) {
      const target = now + ms;
      for (;;) {
        const due = [...pending.entries()].filter(([, t]) => t.at <= target).sort((a, b) => a[1].at - b[1].at);
        if (!due.length) break;
        const [id, t] = due[0];
        pending.delete(id);
        now = t.at;
        t.fn();
      }
      now = target;
    },
    pendingCount() { return pending.size; },
    nextDelay() { const times = [...pending.values()].map((t) => t.at - now); return times.length ? Math.min(...times) : null; },
  };
}

class FakeAbortController {
  constructor() { this.signal = { aborted: false }; FakeAbortController.instances.push(this); }
  abort() { this.signal.aborted = true; }
}
FakeAbortController.instances = [];

function deferred() {
  let resolve, reject;
  const promise = new Promise((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}

const flush = () => new Promise((r) => setImmediate(r));

test("refresh options and default", () => {
  assert.deepEqual(dash.REFRESH_OPTIONS_MS, [30000, 60000, 300000, 600000]);
  assert.equal(dash.DEFAULT_REFRESH_MS, 60000);
});

test("poller fetches immediately, then at the interval, never overlapping", async () => {
  const timers = fakeTimers();
  const runs = [];
  const poller = dash.createPoller({
    run: () => { const d = deferred(); runs.push(d); return d.promise; },
    intervalMs: 60000, setTimeout: timers.setTimeout, clearTimeout: timers.clearTimeout, AbortController: FakeAbortController,
  });
  poller.start();
  await flush();
  assert.equal(runs.length, 1, "immediate fetch on start");
  assert.equal(timers.pendingCount(), 0, "no timer while a request is in flight");
  // Even if a very long time passes, nothing new starts until the first run completes.
  timers.advance(600000);
  assert.equal(runs.length, 1);
  runs[0].resolve();
  await flush();
  assert.equal(timers.pendingCount(), 1, "timer scheduled after completion");
  assert.equal(timers.nextDelay(), 60000);
  timers.advance(59999);
  assert.equal(runs.length, 1);
  timers.advance(1);
  await flush();
  assert.equal(runs.length, 2);
  poller.stop();
});

test("changing the interval reschedules without duplicate timers", async () => {
  const timers = fakeTimers();
  let runs = 0;
  const poller = dash.createPoller({
    run: () => { runs += 1; return Promise.resolve(); },
    intervalMs: 60000, setTimeout: timers.setTimeout, clearTimeout: timers.clearTimeout, AbortController: FakeAbortController,
  });
  poller.start();
  await flush();
  assert.equal(timers.pendingCount(), 1);
  poller.setInterval(30000);
  assert.equal(timers.pendingCount(), 1, "old timer replaced, not duplicated");
  assert.equal(timers.nextDelay(), 30000);
  poller.setInterval(600000);
  assert.equal(timers.pendingCount(), 1);
  assert.equal(timers.nextDelay(), 600000);
  timers.advance(600000);
  await flush();
  assert.equal(runs, 2);
  assert.equal(timers.pendingCount(), 1);
  poller.stop();
});

test("interval change during an in-flight request applies on completion", async () => {
  const timers = fakeTimers();
  const runs = [];
  const poller = dash.createPoller({
    run: () => { const d = deferred(); runs.push(d); return d.promise; },
    intervalMs: 60000, setTimeout: timers.setTimeout, clearTimeout: timers.clearTimeout, AbortController: FakeAbortController,
  });
  poller.start();
  await flush();
  poller.setInterval(30000);
  assert.equal(timers.pendingCount(), 0, "no timer created while in flight");
  runs[0].resolve();
  await flush();
  assert.equal(timers.nextDelay(), 30000);
  poller.stop();
});

test("failed refresh still schedules the next one", async () => {
  const timers = fakeTimers();
  let runs = 0;
  const poller = dash.createPoller({
    run: () => { runs += 1; return Promise.reject(new Error("down")); },
    intervalMs: 30000, setTimeout: timers.setTimeout, clearTimeout: timers.clearTimeout, AbortController: FakeAbortController,
  });
  poller.start();
  await flush();
  assert.equal(timers.pendingCount(), 1);
  timers.advance(30000);
  await flush();
  assert.equal(runs, 2);
  poller.stop();
});

test("stop cancels the timer and aborts the in-flight request; start is idempotent", async () => {
  const timers = fakeTimers();
  FakeAbortController.instances = [];
  const runs = [];
  const poller = dash.createPoller({
    run: (signal) => { const d = deferred(); runs.push({ d, signal }); return d.promise; },
    intervalMs: 60000, setTimeout: timers.setTimeout, clearTimeout: timers.clearTimeout, AbortController: FakeAbortController,
  });
  poller.start();
  poller.start();
  await flush();
  assert.equal(runs.length, 1);
  poller.stop();
  assert.equal(runs[0].signal.aborted, true, "in-flight request aborted");
  runs[0].d.resolve();
  await flush();
  assert.equal(timers.pendingCount(), 0, "no timer after stop");
  timers.advance(600000);
  assert.equal(runs.length, 1, "no runs after stop");
});

test("formatUptime", () => {
  assert.equal(dash.formatUptime(0), "0s");
  assert.equal(dash.formatUptime(59), "59s");
  assert.equal(dash.formatUptime(61), "1m 1s");
  assert.equal(dash.formatUptime(3661), "1h 1m 1s");
  assert.equal(dash.formatUptime(90061), "1d 1h 1m");
});

test("describeCaller and describeDetail", () => {
  assert.equal(dash.describeCaller({ id: "10.0.0.5", source: "direct_ip" }), "10.0.0.5 (direct)");
  assert.equal(dash.describeCaller({ id: "203.0.113.9", source: "trusted_proxy_ip" }), "203.0.113.9 (via proxy)");
  assert.equal(dash.describeCaller({ id: "unknown", source: "unknown" }), "unknown");
  assert.equal(dash.describeDetail({ format: "code128", width: "363", height: "100" }), "format=code128 · 363x100 px");
  assert.equal(dash.describeDetail({ error: "invalid_value" }), "error=invalid_value");
  assert.equal(dash.describeDetail({}), "");
});

test("buildChartSvg renders real buckets, escapes text and marks process start", () => {
  const load = {
    history_start: "2026-01-01T12:07:30.000Z",
    bucket_seconds: 300,
    hours: 1,
    buckets: [
      { start: "2026-01-01T11:55:00.000Z", total: 0, success: 0, failed: 0 },
      { start: "2026-01-01T12:00:00.000Z", total: 0, success: 0, failed: 0 },
      { start: "2026-01-01T12:05:00.000Z", total: 4, success: 3, failed: 1 },
      { start: "2026-01-01T12:10:00.000Z", total: 2, success: 2, failed: 0 },
    ],
  };
  const svg = dash.buildChartSvg(load, { width: 400, height: 200 });
  assert.match(svg, /^<svg /);
  assert.equal((svg.match(/class="bar-ok"/g) || []).length, 2);
  assert.equal((svg.match(/class="bar-fail"/g) || []).length, 1);
  assert.equal((svg.match(/class="bar-empty"/g) || []).length, 2);
  assert.match(svg, /before process start/);
  assert.match(svg, /class="startline"/);
  assert.ok(!svg.includes("<script"));
  assert.equal(dash.buildChartSvg({ buckets: [] }), "", "empty data yields no chart");
});
