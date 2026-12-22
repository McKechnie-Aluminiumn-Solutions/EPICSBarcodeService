"""In-process diagnostics: request counters, recent transactions and rolling load.

Everything here is process-local and lives in memory. It resets when the
process restarts and, with several Uvicorn workers, each worker keeps its own
independent collector.
"""

from __future__ import annotations

import os
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

BUCKET_SECONDS = 300  # 5-minute load buckets
LOAD_WINDOW_SECONDS = 24 * 3600
RATE_WINDOW_SECONDS = 60

# Paths that never count as barcode workload (and are not recorded as
# transactions): the service's own probes, documentation and diagnostics.
EXCLUDED_PATHS = frozenset({"/health", "/ready", "/docs", "/redoc", "/openapi.json", "/diagnostics"})
EXCLUDED_PREFIXES = ("/api/diagnostics", "/static/", "/docs/")


def is_workload_path(path: str) -> bool:
    if path in EXCLUDED_PATHS:
        return False
    return not path.startswith(EXCLUDED_PREFIXES)


@dataclass(frozen=True)
class Caller:
    id: str  # IP address, or "unknown"
    source: str  # "direct_ip" | "trusted_proxy_ip" | "unknown"


@dataclass(frozen=True)
class Transaction:
    timestamp: str  # UTC ISO-8601, request completion
    method: str
    path: str  # route path only; query values are never recorded
    status: int
    success: bool
    duration_ms: float
    caller: Caller
    request_id: str
    detail: dict[str, object] = field(default_factory=dict)


@dataclass
class _Bucket:
    total: int = 0
    success: int = 0
    failed: int = 0


class DiagnosticsCollector:
    """Thread-safe, bounded request accounting for one process."""

    def __init__(
        self,
        history_limit: int,
        *,
        monotonic: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        if history_limit < 1:
            raise ValueError("history_limit must be positive")
        self._monotonic = monotonic
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._lock = threading.Lock()
        self.history_limit = history_limit
        self.process_id = os.getpid()
        self.started_monotonic = self._monotonic()
        self.started_at = self._now()
        self._total = 0
        self._success = 0
        self._failed = 0
        self._recent: deque[Transaction] = deque(maxlen=history_limit)
        # Load buckets keyed by UTC epoch seconds aligned to BUCKET_SECONDS.
        self._buckets: dict[int, _Bucket] = {}
        # Per-second completion counts for the recent-rate window, keyed by
        # int(monotonic) so the structure stays bounded at RATE_WINDOW_SECONDS+1.
        self._rate_seconds: dict[int, int] = {}

    # -- recording -----------------------------------------------------------

    def record(
        self,
        *,
        method: str,
        path: str,
        status: int,
        duration_ms: float,
        caller: Caller,
        request_id: str,
        detail: dict[str, object] | None = None,
    ) -> Transaction:
        """Count one completed workload request exactly once."""
        completed = self._now()
        transaction = Transaction(
            timestamp=_iso(completed),
            method=method,
            path=path,
            status=status,
            success=status < 400,
            duration_ms=round(duration_ms, 2),
            caller=caller,
            request_id=request_id,
            detail=dict(detail or {}),
        )
        epoch = int(completed.timestamp())
        bucket_key = epoch - epoch % BUCKET_SECONDS
        second = int(self._monotonic())
        with self._lock:
            self._total += 1
            if transaction.success:
                self._success += 1
            else:
                self._failed += 1
            self._recent.appendleft(transaction)
            bucket = self._buckets.setdefault(bucket_key, _Bucket())
            bucket.total += 1
            if transaction.success:
                bucket.success += 1
            else:
                bucket.failed += 1
            self._rate_seconds[second] = self._rate_seconds.get(second, 0) + 1
            self._prune_locked(epoch, second)
        return transaction

    def _prune_locked(self, epoch: int, second: int) -> None:
        oldest_bucket = epoch - LOAD_WINDOW_SECONDS
        for key in [k for k in self._buckets if k + BUCKET_SECONDS <= oldest_bucket]:
            del self._buckets[key]
        oldest_second = second - RATE_WINDOW_SECONDS
        for key in [k for k in self._rate_seconds if k <= oldest_second]:
            del self._rate_seconds[key]

    # -- snapshots -----------------------------------------------------------

    def uptime_seconds(self) -> float:
        return max(0.0, self._monotonic() - self.started_monotonic)

    def summary(self) -> dict[str, object]:
        now_mono = self._monotonic()
        now = self._now()
        uptime = max(0.0, now_mono - self.started_monotonic)
        window_start = int(now_mono) - RATE_WINDOW_SECONDS
        with self._lock:
            total, success, failed = self._total, self._success, self._failed
            recent = sum(count for sec, count in self._rate_seconds.items() if sec > window_start)
        # The rate window cannot be longer than the process has existed.
        effective_window = min(RATE_WINDOW_SECONDS, max(uptime, 1.0))
        return {
            "snapshot_at": _iso(now),
            "started_at": _iso(self.started_at),
            "uptime_seconds": round(uptime, 3),
            "process_id": self.process_id,
            "scope": "process-local",
            "requests": {"total": total, "successful": success, "failed": failed},
            "rate": {
                "window_seconds": RATE_WINDOW_SECONDS,
                "recent_requests": recent,
                "recent_per_second": round(recent / effective_window, 4),
                "lifetime_per_second": round(total / uptime, 6) if uptime > 0 else 0.0,
            },
            "history": {"limit": self.history_limit, "stored": len(self._recent)},
            "classification": {"success": "status < 400", "failed": "status >= 400 or unhandled exception"},
            "excluded_paths": sorted(EXCLUDED_PATHS),
            "excluded_prefixes": list(EXCLUDED_PREFIXES),
        }

    def transactions(self, limit: int) -> list[dict[str, object]]:
        if limit < 1:
            raise ValueError("limit must be positive")
        with self._lock:
            items = list(self._recent)[:limit]
        return [asdict(item) for item in items]

    def load(self, hours: int = 24) -> dict[str, object]:
        """Fixed-width buckets covering the last ``hours`` hours, oldest first."""
        if not 1 <= hours <= 24:
            raise ValueError("hours must be between 1 and 24")
        now = self._now()
        epoch = int(now.timestamp())
        current_key = epoch - epoch % BUCKET_SECONDS
        count = hours * 3600 // BUCKET_SECONDS
        first_key = current_key - (count - 1) * BUCKET_SECONDS
        with self._lock:
            snapshot = {k: _Bucket(b.total, b.success, b.failed) for k, b in self._buckets.items()}
        buckets = []
        for key in range(first_key, current_key + 1, BUCKET_SECONDS):
            bucket = snapshot.get(key, _Bucket())
            buckets.append(
                {
                    "start": _iso(datetime.fromtimestamp(key, tz=timezone.utc)),
                    "total": bucket.total,
                    "success": bucket.success,
                    "failed": bucket.failed,
                }
            )
        return {
            "snapshot_at": _iso(now),
            "history_start": _iso(self.started_at),
            "bucket_seconds": BUCKET_SECONDS,
            "hours": hours,
            "buckets": buckets,
        }


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
