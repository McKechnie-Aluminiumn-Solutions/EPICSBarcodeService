"""HTTP API behaviour: barcode routes, legacy compatibility, errors, metadata, health."""

from __future__ import annotations

import base64
import json
import logging
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from barcode_service import __version__
from barcode_service.app import create_app
from barcode_service.logging_config import JsonFormatter
from tests.conftest import open_png, make_settings


def test_barcode_returns_png_with_headers(client: TestClient) -> None:
    response = client.get("/barcode", params={"value": "EPICS-0001", "format": "code128"})
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.headers["x-barcode-format"] == "code128"
    assert response.headers["cache-control"].startswith("public, max-age=3600")
    assert response.headers["content-disposition"] == 'inline; filename="code128.png"'
    assert len(response.headers["x-request-id"]) == 32
    image = open_png(response.content)
    assert image.size == (int(response.headers["x-image-width"]), int(response.headers["x-image-height"]))


def test_barcode_defaults_to_code128(client: TestClient, decoder) -> None:
    response = client.get("/barcode", params={"value": "DEFAULT"})
    assert response.status_code == 200
    assert response.headers["x-barcode-format"] == "code128"
    assert decoder.decode_one(response.content).text == "DEFAULT"


def test_barcode_options_change_output(client: TestClient) -> None:
    base = open_png(client.get("/barcode", params={"value": "OPT", "format": "code128"}).content)
    scaled = open_png(client.get("/barcode", params={"value": "OPT", "format": "code128", "scale": 6}).content)
    no_text = open_png(client.get("/barcode", params={"value": "OPT", "format": "code128", "text": "false"}).content)
    taller = open_png(client.get("/barcode", params={"value": "OPT", "format": "code128", "height": 300}).content)
    assert scaled.width == base.width * 2
    assert no_text.size == base.size  # text toggles layout, not the delivered size
    assert base.height == 100
    assert taller.height == 300


def test_head_request_supported(client: TestClient) -> None:
    response = client.head("/barcode", params={"value": "HEAD", "format": "qr"})
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content == b""


def test_incoming_request_id_is_echoed(client: TestClient) -> None:
    response = client.get("/health", headers={"X-Request-ID": "trace-123"})
    assert response.headers["x-request-id"] == "trace-123"
    unsafe = client.get("/health", headers={"X-Request-ID": "bad id with spaces"})
    assert unsafe.headers["x-request-id"] != "bad id with spaces"


@pytest.mark.parametrize(
    ("params", "code", "param"),
    [
        ({}, "missing_parameter", "value"),
        ({"value": "x", "format": "code93"}, "unsupported_format", "format"),
        ({"value": "", "format": "qr"}, "invalid_value", "value"),
        ({"value": "12", "format": "ean13"}, "invalid_value", "value"),
        ({"value": "x", "scale": "big"}, "invalid_parameter", "scale"),
        ({"value": "x", "scale": 0}, "invalid_parameter", "scale"),
        ({"value": "x", "height": 5000}, "invalid_parameter", "height"),
        ({"value": "x", "height": 0}, "invalid_parameter", "height"),
        ({"value": "x", "height": -50}, "invalid_parameter", "height"),
        ({"value": "x", "height": "fifty"}, "invalid_parameter", "height"),
        ({"value": "x", "height": 12}, "dimensions_too_small", "height"),
        ({"value": "x", "text": "maybe"}, "invalid_parameter", "text"),
        ({"value": "y" * 2000}, "value_too_long", "value"),
    ],
)
def test_client_errors_use_consistent_contract(client: TestClient, params, code, param) -> None:
    response = client.get("/barcode", params=params)
    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == code
    assert body["error"]["param"] == param
    assert body["error"]["message"]
    assert body["request_id"] == response.headers["x-request-id"]


def test_image_too_large_error(client: TestClient) -> None:
    response = client.get("/barcode", params={"value": "x" * 1000, "format": "code128", "scale": 20, "height": 1000})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "image_too_large"


def test_not_found_and_method_not_allowed(client: TestClient) -> None:
    missing = client.get("/does-not-exist")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"
    wrong_method = client.post("/barcode", params={"value": "x"})
    assert wrong_method.status_code == 405
    assert wrong_method.json()["error"]["code"] == "method_not_allowed"


def test_unhandled_exception_is_masked() -> None:
    app = create_app(make_settings())

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("secret internal detail")

    # create_app reconfigures root logging, so attach a capture handler afterwards.
    records: list[logging.LogRecord] = []
    handler = logging.Handler()
    handler.emit = records.append  # type: ignore[method-assign]
    error_logger = logging.getLogger("barcode_service.errors")
    error_logger.addHandler(handler)
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            response = client.get("/boom")
    finally:
        error_logger.removeHandler(handler)
    assert response.status_code == 500
    assert response.json()["error"] == {"code": "internal_error", "message": "Internal server error."}
    assert "secret internal detail" not in response.text
    assert response.headers["x-request-id"] == response.json()["request_id"]
    assert any("unhandled error" in record.getMessage() for record in records)


# ---------------------------------------------------------------------------
# Legacy compatibility (/generate, /types)
# ---------------------------------------------------------------------------


def test_legacy_generate_with_type_parameter(client: TestClient, decoder) -> None:
    response = client.get("/generate", params={"data": "LEGACY-1", "type": "code128"})
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert decoder.decode_one(response.content).text == "LEGACY-1"


def test_legacy_generate_defaults_and_barcode_type_alias(client: TestClient, decoder) -> None:
    default = client.get("/generate", params={"data": "LEGACY-2"})
    assert default.headers["x-barcode-format"] == "code128"
    aliased = client.get("/generate", params={"data": "590123412345", "barcode_type": "ean13"})
    assert aliased.headers["x-barcode-format"] == "ean13"
    assert decoder.decode_one(aliased.content).text == "5901234123457"


def test_legacy_generate_width_height_hints(client: TestClient) -> None:
    default = open_png(client.get("/generate", params={"data": "SIZE", "type": "code128"}).content)
    wider = open_png(client.get("/generate", params={"data": "SIZE", "type": "code128", "width": 600}).content)
    taller = open_png(client.get("/generate", params={"data": "SIZE", "type": "code128", "height": 200}).content)
    assert wider.width == default.width * 2
    assert taller.height == 200


def test_legacy_generate_base64_output(client: TestClient, decoder) -> None:
    response = client.get("/generate", params={"data": "B64", "type": "qr", "output_format": "base64"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    body = response.json()
    assert body["media_type"] == "image/png"
    assert body["format"] == "qr"
    png = base64.b64decode(body["image"])
    assert decoder.decode_one(png).text == "B64"
    assert open_png(png).size == (body["width"], body["height"])


def test_legacy_generate_rejects_unknown_type_instead_of_silent_fallback(client: TestClient) -> None:
    response = client.get("/generate", params={"data": "x", "type": "unknown"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "unsupported_format"


def test_legacy_generate_missing_data(client: TestClient) -> None:
    response = client.get("/generate")
    assert response.status_code == 400
    assert response.json()["error"]["param"] == "data"


def test_legacy_types_endpoint(client: TestClient) -> None:
    body = client.get("/types").json()
    assert {"code128", "ean13", "qr", "datamatrix", "pdf417", "gs1", "gs1-128"} <= set(body["supported_types"])


# ---------------------------------------------------------------------------
# Metadata and operations
# ---------------------------------------------------------------------------


def test_formats_endpoint(client: TestClient) -> None:
    body = client.get("/formats").json()
    names = [entry["name"] for entry in body["formats"]]
    assert names == ["code128", "code39", "ean13", "ean8", "upca", "itf", "gs1-128", "qr", "datamatrix", "pdf417"]
    qr = next(entry for entry in body["formats"] if entry["name"] == "qr")
    assert qr["kind"] == "matrix"
    assert qr["supports_text"] is False
    assert "qrcode" in qr["aliases"]


def test_root_descriptor(client: TestClient) -> None:
    body = client.get("/").json()
    assert body["version"] == __version__
    assert body["endpoints"]["barcode"].startswith("/barcode?")
    assert body["endpoints"]["docs"] == "/docs"


def test_openapi_available_by_default(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    assert "/barcode" in schema["paths"]
    assert "/generate" in schema["paths"]
    assert client.get("/docs").status_code == 200


def test_docs_can_be_disabled() -> None:
    with TestClient(create_app(make_settings(docs_enabled=False))) as client:
        assert client.get("/openapi.json").status_code == 404
        assert client.get("/docs").status_code == 404
        assert "docs" not in client.get("/").json()["endpoints"]


def test_health_and_ready(client: TestClient) -> None:
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "service": "epics-barcode-service", "version": __version__}
    ready = client.get("/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"
    assert set(ready.json()["checks"].values()) == {"ok"}


def test_ready_reports_not_ready_before_startup() -> None:
    app = create_app(make_settings())
    # Without entering the lifespan context the self-test has not run.
    response = TestClient(app).get("/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"


def test_cache_headers_disabled_when_max_age_zero() -> None:
    with TestClient(create_app(make_settings(cache_max_age=0))) as client:
        response = client.get("/barcode", params={"value": "x"})
        assert response.headers["cache-control"] == "no-store"


def test_cors_headers_when_configured() -> None:
    with TestClient(create_app(make_settings(cors_origins=("https://reports.example",)))) as client:
        response = client.get("/barcode", params={"value": "x"}, headers={"Origin": "https://reports.example"})
        assert response.headers["access-control-allow-origin"] == "https://reports.example"


def test_concurrent_requests_are_independent(client: TestClient, decoder) -> None:
    values = [f"CONC-{i:03d}" for i in range(40)]

    def fetch(value: str) -> str:
        response = client.get("/barcode", params={"value": value, "format": "code128"})
        assert response.status_code == 200
        return decoder.decode_one(response.content).text

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(fetch, values))
    assert results == values


def test_json_log_formatter_includes_request_context() -> None:
    record = logging.LogRecord("barcode_service.access", logging.INFO, __file__, 1, "request completed", (), None)
    record.request_id = "abc"
    record.status = 200
    payload = json.loads(JsonFormatter().format(record))
    assert payload["message"] == "request completed"
    assert payload["request_id"] == "abc"
    assert payload["status"] == 200
    assert payload["level"] == "INFO"
