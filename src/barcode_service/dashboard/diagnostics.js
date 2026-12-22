/* EPICS Barcode Service - diagnostics dashboard (read-only).
 *
 * Plain browser JavaScript, no build step. The pure helpers (poller,
 * formatting, chart builder) are also exported for Node tests.
 */
(function (root, factory) {
  var api = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.EpicsDiagnostics = api;
  }
})(typeof window !== "undefined" ? window : null, function () {
  "use strict";

  var REFRESH_OPTIONS_MS = [30000, 60000, 300000, 600000];
  var DEFAULT_REFRESH_MS = 60000;

  /* ------------------------------------------------------------------ */
  /* Poller: one in-flight run at a time, timer scheduled after completion */
  /* ------------------------------------------------------------------ */

  function createPoller(options) {
    var run = options.run; // function(signal) -> Promise
    var intervalMs = options.intervalMs || DEFAULT_REFRESH_MS;
    var setTimer = options.setTimeout || setTimeout;
    var clearTimer = options.clearTimeout || clearTimeout;
    var AbortCtor = options.AbortController || (typeof AbortController !== "undefined" ? AbortController : null);

    var timer = null;
    var inFlight = false;
    var stopped = true;
    var controller = null;
    var runs = 0;

    function schedule() {
      if (stopped) return;
      if (timer !== null) clearTimer(timer);
      timer = setTimer(function () {
        timer = null;
        tick();
      }, intervalMs);
    }

    function tick() {
      if (stopped || inFlight) return; // never overlap requests
      inFlight = true;
      runs += 1;
      controller = AbortCtor ? new AbortCtor() : null;
      var signal = controller ? controller.signal : undefined;
      var finished = function () {
        inFlight = false;
        controller = null;
        schedule();
      };
      Promise.resolve()
        .then(function () { return run(signal); })
        .then(finished, finished);
    }

    return {
      start: function () {
        if (!stopped) return;
        stopped = false;
        tick(); // fetch immediately
      },
      stop: function () {
        stopped = true;
        if (timer !== null) { clearTimer(timer); timer = null; }
        if (controller) { controller.abort(); controller = null; }
      },
      setInterval: function (ms) {
        intervalMs = ms;
        if (!stopped && !inFlight) schedule(); // reschedule from now with the new interval
        // When a run is in flight the completion handler schedules with the new interval.
      },
      getInterval: function () { return intervalMs; },
      isInFlight: function () { return inFlight; },
      hasPendingTimer: function () { return timer !== null; },
      runCount: function () { return runs; }
    };
  }

  /* ------------------------------------------------------------------ */
  /* Formatting helpers                                                  */
  /* ------------------------------------------------------------------ */

  function formatUptime(seconds) {
    seconds = Math.max(0, Math.floor(seconds || 0));
    var d = Math.floor(seconds / 86400);
    var h = Math.floor((seconds % 86400) / 3600);
    var m = Math.floor((seconds % 3600) / 60);
    var s = seconds % 60;
    if (d > 0) return d + "d " + h + "h " + m + "m";
    if (h > 0) return h + "h " + m + "m " + s + "s";
    if (m > 0) return m + "m " + s + "s";
    return s + "s";
  }

  function formatNumber(n) {
    return (n === null || n === undefined) ? "–" : Number(n).toLocaleString();
  }

  function formatLocalTime(iso) {
    var d = new Date(iso);
    if (isNaN(d.getTime())) return iso || "";
    return d.toLocaleString();
  }

  function formatClock(date) {
    var hh = String(date.getHours()).padStart(2, "0");
    var mm = String(date.getMinutes()).padStart(2, "0");
    return hh + ":" + mm;
  }

  function describeCaller(caller) {
    if (!caller) return "unknown";
    var label = { direct_ip: "direct", trusted_proxy_ip: "via proxy", unknown: "unknown" }[caller.source] || caller.source;
    return caller.id === "unknown" ? "unknown" : caller.id + " (" + label + ")";
  }

  function describeDetail(detail) {
    if (!detail) return "";
    var parts = [];
    if (detail.error) parts.push("error=" + detail.error);
    if (detail.format) parts.push("format=" + detail.format);
    if (detail.width && detail.height) parts.push(detail.width + "x" + detail.height + " px");
    return parts.join(" · ");
  }

  /* ------------------------------------------------------------------ */
  /* Chart: stacked bars per bucket as an SVG string                      */
  /* ------------------------------------------------------------------ */

  function escapeHtml(text) {
    return String(text).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function buildChartSvg(load, opts) {
    opts = opts || {};
    var buckets = (load && load.buckets) || [];
    if (!buckets.length) return "";
    var width = opts.width || 1000;
    var height = opts.height || 220;
    var padL = 36, padR = 8, padT = 10, padB = 28;
    var plotW = width - padL - padR;
    var plotH = height - padT - padB;
    var max = 0;
    buckets.forEach(function (b) { if (b.total > max) max = b.total; });
    var scaleMax = max > 0 ? max : 1;
    var barW = plotW / buckets.length;
    var historyStart = load.history_start ? new Date(load.history_start).getTime() : null;
    var bucketMs = (load.bucket_seconds || 300) * 1000;

    var parts = ['<svg viewBox="0 0 ' + width + " " + height + '" preserveAspectRatio="none" xmlns="http://www.w3.org/2000/svg">'];
    // y-axis gridlines and labels
    var ticks = max > 0 ? [0, Math.ceil(scaleMax / 2), scaleMax] : [0];
    ticks.forEach(function (t) {
      var y = padT + plotH - (t / scaleMax) * plotH;
      parts.push('<line class="axis" x1="' + padL + '" x2="' + (width - padR) + '" y1="' + y.toFixed(1) + '" y2="' + y.toFixed(1) + '"/>');
      parts.push('<text class="tick" x="' + (padL - 4) + '" y="' + (y + 3).toFixed(1) + '" text-anchor="end">' + t + "</text>");
    });
    // bars
    buckets.forEach(function (b, i) {
      var x = padL + i * barW;
      var start = new Date(b.start).getTime();
      var beforeStart = historyStart !== null && start + bucketMs <= historyStart;
      var title = formatLocalTime(b.start) + ": " + b.total + " requests (" + b.success + " ok, " + b.failed + " failed)";
      if (beforeStart) title = formatLocalTime(b.start) + ": before process start (no data)";
      parts.push("<g><title>" + escapeHtml(title) + "</title>");
      if (b.total === 0) {
        parts.push('<rect class="bar-empty" x="' + x.toFixed(2) + '" y="' + (padT + plotH - 1) + '" width="' + Math.max(barW - 0.5, 0.5).toFixed(2) + '" height="1"/>');
      } else {
        var hOk = (b.success / scaleMax) * plotH;
        var hFail = (b.failed / scaleMax) * plotH;
        var yFail = padT + plotH - hFail;
        var yOk = yFail - hOk;
        if (hFail > 0) parts.push('<rect class="bar-fail" x="' + x.toFixed(2) + '" y="' + yFail.toFixed(2) + '" width="' + Math.max(barW - 0.5, 0.5).toFixed(2) + '" height="' + hFail.toFixed(2) + '"/>');
        if (hOk > 0) parts.push('<rect class="bar-ok" x="' + x.toFixed(2) + '" y="' + yOk.toFixed(2) + '" width="' + Math.max(barW - 0.5, 0.5).toFixed(2) + '" height="' + hOk.toFixed(2) + '"/>');
      }
      parts.push("</g>");
    });
    // x-axis labels every 3 hours (36 buckets of 5 minutes), in local time
    var labelEvery = Math.max(1, Math.round(buckets.length / 8));
    buckets.forEach(function (b, i) {
      if (i % labelEvery !== 0) return;
      var x = padL + i * barW;
      var d = new Date(b.start);
      parts.push('<line class="axis" x1="' + x.toFixed(1) + '" x2="' + x.toFixed(1) + '" y1="' + (padT + plotH) + '" y2="' + (padT + plotH + 4) + '"/>');
      parts.push('<text class="tick" x="' + x.toFixed(1) + '" y="' + (height - 8) + '">' + formatClock(d) + "</text>");
    });
    // process start marker
    if (historyStart !== null) {
      var first = new Date(buckets[0].start).getTime();
      var last = new Date(buckets[buckets.length - 1].start).getTime() + bucketMs;
      if (historyStart > first && historyStart < last) {
        var xs = padL + ((historyStart - first) / (last - first)) * plotW;
        parts.push('<line class="startline" x1="' + xs.toFixed(1) + '" x2="' + xs.toFixed(1) + '" y1="' + padT + '" y2="' + (padT + plotH) + '"><title>process start</title></line>');
      }
    }
    parts.push("</svg>");
    return parts.join("");
  }

  /* ------------------------------------------------------------------ */
  /* DOM wiring                                                          */
  /* ------------------------------------------------------------------ */

  function mount(doc) {
    var $ = function (id) { return doc.getElementById(id); };
    var select = $("refresh-interval");
    var statusEl = $("refresh-status");
    var lastEl = $("last-refresh");
    var lastSuccess = null;

    function setStatus(kind, text) {
      statusEl.className = "status status-" + kind;
      statusEl.textContent = text;
    }

    function fetchJson(url, signal) {
      return fetch(url, { signal: signal, cache: "no-store", headers: { Accept: "application/json" } }).then(function (r) {
        if (!r.ok) throw new Error(url + " -> HTTP " + r.status);
        return r.json();
      });
    }

    function renderSummary(s) {
      $("card-uptime").textContent = formatUptime(s.uptime_seconds);
      $("card-started").textContent = "since " + formatLocalTime(s.started_at);
      $("card-total").textContent = formatNumber(s.requests.total);
      $("card-success").textContent = formatNumber(s.requests.successful);
      $("card-failed").textContent = formatNumber(s.requests.failed);
      $("card-rate").textContent = Number(s.rate.recent_per_second).toFixed(2);
      $("card-rate-note").textContent = "requests/second, last " + s.rate.window_seconds + " s (lifetime avg " + Number(s.rate.lifetime_per_second).toFixed(3) + "/s)";
    }

    function renderLoad(load) {
      var host = $("load-chart");
      var total = 0;
      load.buckets.forEach(function (b) { total += b.total; });
      if (total === 0) {
        host.innerHTML = '<p class="empty">No requests recorded in the last ' + load.hours + ' hours. History starts at process start (' + escapeHtml(formatLocalTime(load.history_start)) + ').</p>';
      } else {
        host.innerHTML = buildChartSvg(load, { width: 1000, height: 220 });
      }
      $("load-note").textContent = total.toLocaleString() + " requests in window · 5-minute buckets · history starts " + formatLocalTime(load.history_start);
    }

    function renderTransactions(data) {
      var body = $("tx-body");
      $("tx-note").textContent = "showing " + data.count + " of " + data.history_limit + " retained (newest first)";
      if (!data.transactions.length) {
        body.innerHTML = '<tr><td colspan="7" class="empty">No transactions recorded yet.</td></tr>';
        return;
      }
      body.innerHTML = data.transactions.map(function (t) {
        return "<tr>" +
          "<td>" + escapeHtml(formatLocalTime(t.timestamp)) + "</td>" +
          "<td><code>" + escapeHtml(t.method + " " + t.path) + "</code></td>" +
          "<td>" + escapeHtml(describeCaller(t.caller)) + "</td>" +
          "<td>" + t.status + "</td>" +
          '<td><span class="outcome ' + (t.success ? "outcome-ok" : "outcome-fail") + '">' + (t.success ? "success" : "failed") + "</span></td>" +
          "<td>" + Number(t.duration_ms).toFixed(1) + " ms</td>" +
          '<td class="detail">' + escapeHtml(describeDetail(t.detail)) + "</td>" +
          "</tr>";
      }).join("");
    }

    function refresh(signal) {
      setStatus("busy", "Refreshing…");
      return Promise.all([
        fetchJson("/api/diagnostics/summary", signal),
        fetchJson("/api/diagnostics/load?hours=24", signal),
        fetchJson("/api/diagnostics/transactions", signal)
      ]).then(function (results) {
        renderSummary(results[0]);
        renderLoad(results[1]);
        renderTransactions(results[2]);
        lastSuccess = new Date();
        lastEl.textContent = "Last successful refresh: " + lastSuccess.toLocaleTimeString();
        setStatus("ok", "Live");
      }).catch(function (err) {
        if (err && err.name === "AbortError") return;
        setStatus(lastSuccess ? "stale" : "error", lastSuccess ? "Stale - refresh failed" : "Unavailable");
        lastEl.textContent = (lastSuccess ? "Last successful refresh: " + lastSuccess.toLocaleTimeString() : "Last successful refresh: never") + " · " + (err && err.message ? err.message : "request failed");
      });
    }

    select.value = String(DEFAULT_REFRESH_MS);
    var poller = createPoller({ run: refresh, intervalMs: DEFAULT_REFRESH_MS });
    select.addEventListener("change", function () {
      poller.setInterval(Number(select.value));
    });
    var win = doc.defaultView || window;
    win.addEventListener("pagehide", function () { poller.stop(); });
    win.addEventListener("beforeunload", function () { poller.stop(); });
    poller.start();
    return poller;
  }

  return {
    REFRESH_OPTIONS_MS: REFRESH_OPTIONS_MS,
    DEFAULT_REFRESH_MS: DEFAULT_REFRESH_MS,
    createPoller: createPoller,
    formatUptime: formatUptime,
    describeCaller: describeCaller,
    describeDetail: describeDetail,
    buildChartSvg: buildChartSvg,
    mount: mount
  };
});
