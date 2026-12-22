"""Shared pytest fixtures and helpers."""

from __future__ import annotations

import io
from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from barcode_service.app import create_app
from barcode_service.config import Settings

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def make_settings(**overrides: object) -> Settings:
    base: dict[str, object] = {"log_level": "WARNING", "access_log": False}
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


@pytest.fixture(scope="session")
def settings() -> Settings:
    return make_settings()


@pytest.fixture(scope="session")
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings), client=("10.0.0.5", 40000)) as test_client:
        yield test_client


def open_png(data: bytes) -> Image.Image:
    assert data.startswith(PNG_SIGNATURE), "response is not a PNG image"
    image = Image.open(io.BytesIO(data))
    image.load()
    assert image.format == "PNG"
    return image


@dataclass(frozen=True)
class Decoded:
    format: str
    text: str


class Decoder:
    """Thin wrapper over zxing-cpp used to prove generated images are scannable."""

    def __init__(self, module: object) -> None:
        self._zxing = module

    def decode(self, data: bytes) -> list[Decoded]:
        image = open_png(data)
        results = self._zxing.read_barcodes(image)  # type: ignore[attr-defined]
        return [Decoded(r.format.name, r.text) for r in results]

    def decode_one(self, data: bytes) -> Decoded:
        results = self.decode(data)
        assert len(results) == 1, f"expected exactly one symbol, decoded {results!r}"
        return results[0]


@pytest.fixture(scope="session")
def decoder() -> Decoder:
    zxing = pytest.importorskip("zxingcpp", reason="zxing-cpp not installed; decode validation skipped")
    return Decoder(zxing)
