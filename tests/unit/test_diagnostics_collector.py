"""DiagnosticsCollector: counting, retention, rate window, rolling buckets (controlled clock)."""

from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone

import pytest

from barcode_service.diagnostics import Caller, DiagnosticsCollector, is_workload_path
from barcode_service.diagnostics.collector import BUCKET_SECONDS, LOAD_WINDOW_SECONDS, RATE_WINDOW_SECONDS

CALLER = Caller("10.0.0.5", "direct_ip")


class FakeClock:
    def __init__(self, start: datetime | None = None) -> None:
        self.mono = 1000.0
        self.wall = start or datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)

    def advance(self, seconds: float) -> None:
        self.mono += seconds
        self.wall += timedelta(seconds=seconds)

    def monotonic(self) -> float:
        return self.mono

    def now(self) -> datetime:
        return self.wall


def make(limit: int = 100, clock: FakeClock | None = None) -> tuple[DiagnosticsCollector, FakeClock]:
    clock = clock or FakeClock()
    return DiagnosticsCollector(limit, monotonic=clock.monotonic, now=clock.now), clock


def record(collector: DiagnosticsCollector, status: int = 200, path: str = "/barcode", **kw) -> None:
    collector.record(method="GET", path=path, status=status, duration_ms=1.5, caller=CALLER, request_id="r", **kw)


def test_counts_success_and_failure_exactly_once() -> None:
    collector, _ = make()
    for status in (200, 200, 400, 404, 500, 302):
        record(collector, status)
    requests = collector.summary()["requests"]
    assert requests == {"total": 6, "successful": 3, "failed": 3}
    assert requests["total"] == requests["successful"] + requests["failed"]


def test_zero_traffic_summary_has_no_division_errors() -> None:
    collector, clock = make()
    summary = collector.summary()
    assert summary["requests"] == {"total": 0, "successful": 0, "failed": 0}
    assert summary["rate"]["recent_per_second"] == 0.0
    assert summary["rate"]["lifetime_per_second"] == 0.0
    assert summary["uptime_seconds"] == 0.0
    clock.advance(90)
    assert collector.summary()["uptime_seconds"] == 90.0


def test_uptime_uses_monotonic_clock_and_reports_start_time() -> None:
    collector, clock = make()
    clock.advance(3661.5)
    summary = collector.summary()
    assert summary["uptime_seconds"] == 3661.5
    assert summary["started_at"] == "2026-01-01T12:00:00.000Z"
    assert summary["snapshot_at"] == "2026-01-01T13:01:01.500Z"


def test_recent_rate_window_expires() -> None:
    collector, clock = make()
    clock.advance(120)  # uptime longer than the window so the divisor is 60
    for _ in range(30):
        record(collector)
    rate = collector.summary()["rate"]
    assert rate["recent_requests"] == 30
    assert rate["recent_per_second"] == pytest.approx(0.5)
    clock.advance(30)
    record(collector)
    assert collector.summary()["rate"]["recent_requests"] == 31
    clock.advance(RATE_WINDOW_SECONDS - 29)  # first 30 are now outside the window
    assert collector.summary()["rate"]["recent_requests"] == 1
    clock.advance(RATE_WINDOW_SECONDS)
    assert collector.summary()["rate"]["recent_requests"] == 0
    assert collector.summary()["rate"]["recent_per_second"] == 0.0
    assert collector.summary()["requests"]["total"] == 31  # lifetime counters untouched


def test_recent_rate_divisor_is_capped_by_uptime() -> None:
    collector, clock = make()
    clock.advance(10)
    for _ in range(5):
        record(collector)
    assert collector.summary()["rate"]["recent_per_second"] == pytest.approx(0.5)


def test_retention_cap_and_newest_first_order() -> None:
    collector, clock = make(limit=10)
    for i in range(25):
        clock.advance(1)
        record(collector, path=f"/p{i}")
    items = collector.transactions(100)
    assert len(items) == 10
    assert [t["path"] for t in items] == [f"/p{i}" for i in range(24, 14, -1)]
    assert collector.transactions(3)[0]["path"] == "/p24"
    assert collector.summary()["history"] == {"limit": 10, "stored": 10}
    assert collector.summary()["requests"]["total"] == 25


@pytest.mark.parametrize("bad", [0, -1])
def test_transactions_limit_must_be_positive(bad: int) -> None:
    collector, _ = make()
    with pytest.raises(ValueError):
        collector.transactions(bad)


def test_history_limit_must_be_positive() -> None:
    with pytest.raises(ValueError):
        DiagnosticsCollector(0)


def test_transaction_record_shape_and_detail_copy() -> None:
    collector, _ = make()
    detail = {"format": "code128", "width": "363", "height": "100"}
    record(collector, detail=detail)
    detail["format"] = "mutated"
    item = collector.transactions(1)[0]
    assert item["detail"] == {"format": "code128", "width": "363", "height": "100"}
    assert item["caller"] == {"id": "10.0.0.5", "source": "direct_ip"}
    assert item["timestamp"].endswith("Z")
    assert item["success"] is True and item["status"] == 200


def test_load_buckets_align_to_utc_five_minutes_and_cover_window() -> None:
    collector, clock = make(clock=FakeClock(datetime(2026, 1, 1, 12, 7, 30, tzinfo=timezone.utc)))
    record(collector)
    record(collector, 500)
    clock.advance(BUCKET_SECONDS)  # 12:12:30 -> next bucket
    record(collector)
    load = collector.load(24)
    assert load["bucket_seconds"] == BUCKET_SECONDS
    assert len(load["buckets"]) == LOAD_WINDOW_SECONDS // BUCKET_SECONDS == 288
    assert load["buckets"][-1] == {"start": "2026-01-01T12:10:00.000Z", "total": 1, "success": 1, "failed": 0}
    assert load["buckets"][-2] == {"start": "2026-01-01T12:05:00.000Z", "total": 2, "success": 1, "failed": 1}
    assert load["buckets"][0]["start"] == "2025-12-31T12:15:00.000Z"
    assert all(b["total"] == 0 for b in load["buckets"][:-2])
    assert load["history_start"] == "2026-01-01T12:07:30.000Z"
    assert sum(b["total"] for b in load["buckets"]) == 3


def test_load_hours_window_and_validation() -> None:
    collector, _ = make()
    assert len(collector.load(1)["buckets"]) == 12
    assert len(collector.load(6)["buckets"]) == 72
    for bad in (0, 25):
        with pytest.raises(ValueError):
            collector.load(bad)


def test_expired_buckets_roll_off_after_24_hours() -> None:
    collector, clock = make()
    record(collector)
    clock.advance(LOAD_WINDOW_SECONDS - BUCKET_SECONDS)
    record(collector)
    assert sum(b["total"] for b in collector.load(24)["buckets"]) == 2
    clock.advance(2 * BUCKET_SECONDS)
    record(collector)  # recording prunes buckets older than 24 h
    load = collector.load(24)
    assert sum(b["total"] for b in load["buckets"]) == 2
    assert collector.summary()["requests"]["total"] == 3  # lifetime counters never expire


def test_restart_semantics_are_process_local() -> None:
    first, clock = make()
    record(first)
    clock.advance(5)
    second = DiagnosticsCollector(100, monotonic=clock.monotonic, now=clock.now)
    assert second.summary()["requests"]["total"] == 0
    assert second.summary()["started_at"] == "2026-01-01T12:00:05.000Z"
    assert second.summary()["uptime_seconds"] == 0.0


def test_concurrent_recording_counts_exactly_once() -> None:
    collector, _ = make(limit=50)
    per_thread = 500

    def worker(status: int) -> None:
        for _ in range(per_thread):
            record(collector, status)

    threads = [threading.Thread(target=worker, args=(200 if i % 2 == 0 else 500,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    requests = collector.summary()["requests"]
    assert requests == {"total": 4000, "successful": 2000, "failed": 2000}
    assert len(collector.transactions(1000)) == 50
    assert sum(b["total"] for b in collector.load(24)["buckets"]) == 4000


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/barcode", True), ("/generate", True), ("/formats", True), ("/types", True), ("/", True),
        ("/unknown", True),
        ("/health", False), ("/ready", False), ("/diagnostics", False),
        ("/api/diagnostics/summary", False), ("/api/diagnostics/load", False),
        ("/static/diagnostics.js", False), ("/docs", False), ("/docs/oauth2-redirect", False),
        ("/redoc", False), ("/openapi.json", False),
    ],
)
def test_workload_classification(path: str, expected: bool) -> None:
    assert is_workload_path(path) is expected
