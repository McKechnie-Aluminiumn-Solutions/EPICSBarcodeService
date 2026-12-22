"""Container validation: build the image, run it, probe health, fetch and decode a barcode.

Opt in with ``BARCODE_DOCKER_TESTS=1`` (requires a working Docker engine):

    BARCODE_DOCKER_TESTS=1 pytest -m docker
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.conftest import open_png

pytestmark = pytest.mark.docker

REPO_ROOT = Path(__file__).resolve().parents[2]
IMAGE_TAG = "epics-barcode-service:test"
CONTAINER_NAME = "epics-barcode-service-test"


def _docker_available() -> bool:
    if os.environ.get("BARCODE_DOCKER_TESTS") != "1":
        return False
    if shutil.which("docker") is None:
        return False
    return subprocess.run(["docker", "info"], capture_output=True).returncode == 0


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _run(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=check)


def _health_status() -> str:
    result = _run("inspect", "--format", "{{json .State.Health.Status}}", CONTAINER_NAME, check=False)
    return json.loads(result.stdout or '"unknown"')


@pytest.fixture(scope="module")
def container() -> Iterator[str]:
    if not _docker_available():
        pytest.skip("Docker tests disabled (set BARCODE_DOCKER_TESTS=1) or Docker unavailable")
    _run("build", "-t", IMAGE_TAG, str(REPO_ROOT))
    _run("rm", "-f", CONTAINER_NAME, check=False)
    port = _free_port()
    _run(
        "run", "-d", "--rm", "--name", CONTAINER_NAME,
        "-p", f"127.0.0.1:{port}:8000",
        "-e", "BARCODE_LOG_FORMAT=json",
        IMAGE_TAG,
    )
    base_url = f"http://127.0.0.1:{port}"
    try:
        deadline = time.time() + 60
        while time.time() < deadline:
            if _health_status() == "healthy":
                break
            time.sleep(1)
        else:
            logs = _run("logs", CONTAINER_NAME, check=False)
            pytest.fail(f"container did not become healthy; status={_health_status()!r}\n{logs.stdout}\n{logs.stderr}")
        yield base_url
    finally:
        _run("stop", "-t", "15", CONTAINER_NAME, check=False)


def _get(url: str) -> tuple[int, dict[str, str], bytes]:
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            return response.status, {k.lower(): v for k, v in response.headers.items()}, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, {k.lower(): v for k, v in exc.headers.items()}, exc.read()


def test_container_runs_as_non_root(container: str) -> None:
    result = _run("exec", CONTAINER_NAME, "id", "-u")
    assert result.stdout.strip() != "0"


def test_container_health_endpoints(container: str) -> None:
    status, _, body = _get(f"{container}/health")
    assert status == 200
    assert json.loads(body)["status"] == "ok"
    status, _, body = _get(f"{container}/ready")
    assert status == 200
    assert json.loads(body)["status"] == "ready"


def test_container_generates_decodable_barcode(container: str, decoder) -> None:
    status, headers, body = _get(f"{container}/barcode?value=DOCKER-42&format=code128")
    assert status == 200
    assert headers["content-type"] == "image/png"
    assert open_png(body).width > 0
    assert decoder.decode_one(body).text == "DOCKER-42"

    status, _, body = _get(f"{container}/barcode?value=DOCKER-QR&format=qr")
    assert status == 200
    assert decoder.decode_one(body).text == "DOCKER-QR"

    status, headers, body = _get(f"{container}/barcode?value=123456789&format=code128&width=300&height=50")
    assert status == 200
    assert open_png(body).size == (300, 50)
    assert (headers["x-image-width"], headers["x-image-height"]) == ("300", "50")
    assert decoder.decode_one(body).text == "123456789"


def test_container_rejects_invalid_request(container: str) -> None:
    status, _, body = _get(f"{container}/barcode?value=12&format=ean13")
    assert status == 400
    assert json.loads(body)["error"]["code"] == "invalid_value"


def test_container_serves_diagnostics(container: str) -> None:
    status, headers, body = _get(f"{container}/diagnostics")
    assert status == 200 and headers["content-type"].startswith("text/html")
    assert b'id="refresh-interval"' in body
    status, _, body = _get(f"{container}/api/diagnostics/summary")
    assert status == 200
    summary = json.loads(body)
    # Earlier tests in this module issued barcode requests; probes/diagnostics are excluded.
    assert summary["requests"]["total"] == summary["requests"]["successful"] + summary["requests"]["failed"]
    assert summary["requests"]["failed"] >= 1 and summary["requests"]["successful"] >= 2
    status, _, body = _get(f"{container}/api/diagnostics/transactions?limit=5")
    tx = json.loads(body)["transactions"]
    assert tx and all("?" not in t["path"] for t in tx)
    assert tx[0]["caller"]["source"] in ("direct_ip", "trusted_proxy_ip")


def test_container_logs_are_json_lines(container: str) -> None:
    logs = _run("logs", CONTAINER_NAME)
    lines = [line for line in logs.stdout.splitlines() if line.strip()]
    assert lines
    parsed = [json.loads(line) for line in lines]
    assert any(entry["message"] == "barcode service started" for entry in parsed)
    assert any(entry.get("path") == "/barcode" and entry.get("status") == 200 for entry in parsed)
