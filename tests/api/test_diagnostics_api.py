"""Diagnostics API, middleware instrumentation, caller identity and dashboard assets."""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import Request
from fastapi.testclient import TestClient

from barcode_service.app import create_app
from barcode_service.config import ConfigurationError, Settings, load_settings
from tests.conftest import make_settings, open_png

IP = ("10.0.0.5", 40000)


def new_client(**overrides) -> TestClient:
    return TestClient(create_app(make_settings(**overrides)), client=IP, raise_server_exceptions=False)


def summary(client: TestClient) -> dict:
    return client.get("/api/diagnostics/summary").json()


# ---------------------------------------------------------------------------
# Counting and classification through the real middleware
# ---------------------------------------------------------------------------


def test_counts_2xx_4xx_5xx_and_exceptions_once() -> None:
    with new_client() as client:
        app = client.app

        @app.get("/boom")
        def boom() -> None:
            raise RuntimeError("kaboom")

        assert summary(client)["requests"]["total"] == 0
        client.get("/barcode", params={"value": "OK"})            # 200
        client.get("/barcode", params={"value": "12", "format": "ean13"})  # 400
        client.get("/missing")                                     # 404
        client.post("/barcode")                                    # 405
        client.get("/boom")                                        # 500 via handler
        s = summary(client)
        assert s["requests"] == {"total": 5, "successful": 1, "failed": 4}
        tx = client.get("/api/diagnostics/transactions").json()["transactions"]
        assert [t["status"] for t in tx] == [500, 405, 404, 400, 200]
        assert tx[0]["detail"] == {"error": "internal_error"}
        assert tx[3]["detail"] == {"error": "invalid_value"}
        assert tx[4]["detail"] == {"format": "code128", "width": "231", "height": "100"}


def test_head_and_legacy_routes_are_counted_and_images_unchanged() -> None:
    with new_client() as client:
        client.head("/barcode", params={"value": "H"})
        r = client.get("/generate", params={"data": "L", "type": "code128", "height": 50})
        assert open_png(r.content).height == 50  # BS-003 regression inside instrumented app
        r = client.get("/barcode", params={"value": "123456789", "width": 300, "height": 50})
        assert open_png(r.content).size == (300, 50)  # BS-003.A regression
        s = summary(client)
        assert s["requests"]["total"] == 3
        tx = client.get("/api/diagnostics/transactions").json()["transactions"]
        assert tx[-1]["method"] == "HEAD" and tx[-1]["path"] == "/barcode"


def test_probes_docs_diagnostics_and_assets_are_excluded_from_workload() -> None:
    with new_client() as client:
        for path in ("/health", "/ready", "/docs", "/openapi.json", "/diagnostics",
                     "/static/diagnostics.js", "/static/diagnostics.css", "/static/nope.txt",
                     "/api/diagnostics/summary", "/api/diagnostics/load", "/api/diagnostics/transactions"):
            client.get(path)
        s = summary(client)
        assert s["requests"] == {"total": 0, "successful": 0, "failed": 0}
        assert client.get("/api/diagnostics/transactions").json()["count"] == 0
        assert sum(b["total"] for b in client.get("/api/diagnostics/load").json()["buckets"]) == 0
        # the root descriptor and unknown paths ARE workload
        client.get("/")
        client.get("/not-a-route")
        assert summary(client)["requests"] == {"total": 2, "successful": 1, "failed": 1}


def test_exactly_once_under_concurrent_requests() -> None:
    with new_client(diagnostics_history_limit=50) as client:
        def call(i: int) -> int:
            if i % 3 == 0:
                return client.get("/barcode", params={"value": "x", "format": "nope"}).status_code
            return client.get("/barcode", params={"value": f"C{i}"}).status_code

        with ThreadPoolExecutor(max_workers=8) as pool:
            codes = list(pool.map(call, range(120)))
        assert codes.count(200) == 80 and codes.count(400) == 40
        s = summary(client)
        assert s["requests"] == {"total": 120, "successful": 80, "failed": 40}
        assert s["history"] == {"limit": 50, "stored": 50}
        assert sum(b["total"] for b in client.get("/api/diagnostics/load").json()["buckets"]) == 120


# ---------------------------------------------------------------------------
# Sanitisation and caller identity
# ---------------------------------------------------------------------------


def test_transactions_never_contain_query_values_or_credentials() -> None:
    secret = "SECRET-PAYLOAD-9f8e7d"
    with new_client() as client:
        client.get("/barcode", params={"value": secret, "format": "code128", "token": "hunter2"},
                   headers={"Authorization": "Bearer abc.def", "X-Request-ID": "trace-77"})
        client.get(f"/missing?value={secret}")
        body = client.get("/api/diagnostics/transactions").text
        assert secret not in body
        assert "hunter2" not in body and "abc.def" not in body and "Bearer" not in body
        tx = client.get("/api/diagnostics/transactions").json()["transactions"]
        assert tx[0]["path"] == "/missing" and "?" not in tx[0]["path"]
        assert tx[1]["request_id"] == "trace-77"
        assert set(tx[1]["detail"]) == {"format", "width", "height"}


def test_direct_client_ip_is_recorded_and_forwarded_header_ignored() -> None:
    with new_client(trusted_proxies=("127.0.0.1",)) as client:
        client.get("/barcode", params={"value": "x"}, headers={"X-Forwarded-For": "203.0.113.9"})
        tx = client.get("/api/diagnostics/transactions").json()["transactions"][0]
        assert tx["caller"] == {"id": "10.0.0.5", "source": "direct_ip"}


def test_trusted_proxy_forwarded_for_is_resolved_rightmost_untrusted() -> None:
    with new_client(trusted_proxies=("10.0.0.0/8", "172.16.0.1")) as client:
        client.get("/barcode", params={"value": "x"},
                   headers={"X-Forwarded-For": "198.51.100.7, 203.0.113.9, 172.16.0.1, 10.0.0.9",
                            "X-Forwarded-Proto": "https"})
        tx = client.get("/api/diagnostics/transactions").json()["transactions"][0]
        assert tx["caller"] == {"id": "203.0.113.9", "source": "trusted_proxy_ip"}
        # proxy without forwarded header -> the proxy itself, labelled direct
        client.get("/barcode", params={"value": "y"})
        tx = client.get("/api/diagnostics/transactions").json()["transactions"][0]
        assert tx["caller"] == {"id": "10.0.0.5", "source": "direct_ip"}
        # garbage in the forwarded chain -> unknown, never invented
        client.get("/barcode", params={"value": "z"}, headers={"X-Forwarded-For": "not-an-ip"})
        tx = client.get("/api/diagnostics/transactions").json()["transactions"][0]
        assert tx["caller"] == {"id": "unknown", "source": "unknown"}


def test_forwarded_proto_only_honoured_from_trusted_proxy() -> None:
    def build(trusted: tuple[str, ...]) -> TestClient:
        app = create_app(make_settings(trusted_proxies=trusted))

        @app.get("/scheme")
        def scheme(request: Request) -> dict:
            return {"scheme": request.url.scheme}

        return TestClient(app, client=IP)

    forwarded = {"X-Forwarded-For": "203.0.113.9", "X-Forwarded-Proto": "https"}
    with build(()) as client:
        assert client.get("/scheme", headers=forwarded).json()["scheme"] == "http"
    with build(("10.0.0.5",)) as client:
        assert client.get("/scheme", headers=forwarded).json()["scheme"] == "https"
        assert client.get("/scheme").json()["scheme"] == "http"


def test_non_ip_peer_is_unknown() -> None:
    with TestClient(create_app(make_settings())) as client:  # default peer "testclient"
        client.get("/barcode", params={"value": "x"})
        tx = client.get("/api/diagnostics/transactions").json()["transactions"][0]
        assert tx["caller"] == {"id": "unknown", "source": "unknown"}


# ---------------------------------------------------------------------------
# API shape, validation and access control
# ---------------------------------------------------------------------------


def test_summary_shape(client: TestClient) -> None:
    s = summary(client)
    assert set(s) >= {"snapshot_at", "started_at", "uptime_seconds", "process_id", "scope", "requests", "rate",
                      "history", "classification", "excluded_paths", "excluded_prefixes"}
    assert s["scope"] == "process-local"
    assert s["rate"]["window_seconds"] == 60
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", s["snapshot_at"])
    assert s["requests"]["total"] == s["requests"]["successful"] + s["requests"]["failed"]


def test_transactions_limit_is_capped_and_validated() -> None:
    with new_client(diagnostics_history_limit=10) as client:
        for i in range(15):
            client.get("/barcode", params={"value": str(i)})
        body = client.get("/api/diagnostics/transactions", params={"limit": 500}).json()
        assert body["limit"] == 10 and body["count"] == 10 and body["history_limit"] == 10
        assert client.get("/api/diagnostics/transactions", params={"limit": 3}).json()["count"] == 3
        for bad in ("0", "-1", "abc"):
            r = client.get("/api/diagnostics/transactions", params={"limit": bad})
            assert r.status_code == 400 and r.json()["error"]["param"] == "limit"


def test_load_validation(client: TestClient) -> None:
    assert len(client.get("/api/diagnostics/load", params={"hours": 2}).json()["buckets"]) == 24
    for bad in ("0", "25", "x"):
        r = client.get("/api/diagnostics/load", params={"hours": bad})
        assert r.status_code == 400 and r.json()["error"]["param"] == "hours"


def test_diagnostics_endpoints_are_read_only(client: TestClient) -> None:
    for path in ("/api/diagnostics/summary", "/api/diagnostics/transactions", "/api/diagnostics/load", "/diagnostics"):
        for method in ("post", "put", "delete", "patch"):
            assert getattr(client, method)(path).status_code == 405, (method, path)


def test_network_allow_list() -> None:
    with new_client(diagnostics_allowed_networks=("192.168.0.0/16",)) as client:
        for path in ("/api/diagnostics/summary", "/api/diagnostics/transactions", "/api/diagnostics/load",
                     "/diagnostics", "/static/diagnostics.js"):
            r = client.get(path)
            assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden", path
        assert client.get("/barcode", params={"value": "still works"}).status_code == 200
    with new_client(diagnostics_allowed_networks=("10.0.0.0/8",)) as client:
        assert client.get("/api/diagnostics/summary").status_code == 200
        assert client.get("/diagnostics").status_code == 200
    # a trusted proxy forwarding an outside address is evaluated on the forwarded address
    with new_client(diagnostics_allowed_networks=("10.0.0.0/8",), trusted_proxies=("10.0.0.5",)) as client:
        assert client.get("/api/diagnostics/summary", headers={"X-Forwarded-For": "203.0.113.9"}).status_code == 403


def test_diagnostics_can_be_disabled() -> None:
    with new_client(diagnostics_enabled=False) as client:
        for path in ("/api/diagnostics/summary", "/diagnostics", "/static/diagnostics.js"):
            assert client.get(path).status_code == 404
        assert "diagnostics" not in client.get("/").json()["endpoints"]
        client.get("/barcode", params={"value": "x"})  # still served; counters just not exposed


def test_root_descriptor_and_openapi_list_diagnostics(client: TestClient) -> None:
    endpoints = client.get("/").json()["endpoints"]
    assert endpoints["diagnostics"] == "/diagnostics"
    paths = client.get("/openapi.json").json()["paths"]
    assert {"/api/diagnostics/summary", "/api/diagnostics/transactions", "/api/diagnostics/load"} <= set(paths)
    assert all(set(paths[p]) == {"get"} for p in paths if p.startswith("/api/diagnostics"))


# ---------------------------------------------------------------------------
# Dashboard page and assets
# ---------------------------------------------------------------------------


def test_dashboard_page_structure(client: TestClient) -> None:
    r = client.get("/diagnostics")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    html = r.text
    options = re.findall(r'<option value="(\d+)"( selected)?>([^<]+)</option>', html)
    assert [(v, t) for v, _, t in options] == [("30000", "30 seconds"), ("60000", "1 minute"), ("300000", "5 minutes"), ("600000", "10 minutes")]
    assert [v for v, sel, _ in options if sel] == ["60000"]
    for element_id in ("card-uptime", "card-total", "card-success", "card-failed", "card-rate", "load-chart", "tx-body", "last-refresh", "refresh-status"):
        assert f'id="{element_id}"' in html
    assert 'aria-current="page">Diagnostics' in html
    assert "/static/diagnostics.js" in html and "/static/diagnostics.css" in html
    assert not re.search(r"<(button|form|input)\b", html)  # no actions


def test_dashboard_assets_served_with_types(client: TestClient) -> None:
    js = client.get("/static/diagnostics.js")
    assert js.status_code == 200 and js.headers["content-type"].startswith("application/javascript")
    assert "/api/diagnostics/summary" in js.text and "/api/diagnostics/load" in js.text
    css = client.get("/static/diagnostics.css")
    assert css.status_code == 200 and css.headers["content-type"].startswith("text/css")
    assert client.get("/static/../pyproject.toml").status_code in (400, 404)
    assert client.get("/static/other.js").status_code == 404


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


def test_diagnostics_settings_from_environment() -> None:
    settings = load_settings({
        "BARCODE_DIAGNOSTICS_HISTORY_LIMIT": "250",
        "BARCODE_DIAGNOSTICS_ALLOWED_NETWORKS": "10.0.0.0/8, 192.168.1.5",
        "BARCODE_TRUSTED_PROXIES": "172.18.0.1",
        "BARCODE_DIAGNOSTICS_ENABLED": "false",
    })
    assert settings.diagnostics_history_limit == 250
    assert settings.diagnostics_allowed_networks == ("10.0.0.0/8", "192.168.1.5")
    assert settings.trusted_proxies == ("172.18.0.1",)
    assert settings.diagnostics_enabled is False
    assert Settings().trusted_proxies == ("127.0.0.1",)
    assert Settings().diagnostics_history_limit == 100


@pytest.mark.parametrize("env", [
    {"BARCODE_DIAGNOSTICS_HISTORY_LIMIT": "9"},
    {"BARCODE_DIAGNOSTICS_HISTORY_LIMIT": "10001"},
    {"BARCODE_DIAGNOSTICS_ALLOWED_NETWORKS": "not-a-network"},
    {"BARCODE_TRUSTED_PROXIES": "10.0.0.0/99"},
])
def test_invalid_diagnostics_settings(env: dict[str, str]) -> None:
    with pytest.raises(ConfigurationError):
        load_settings(env)
