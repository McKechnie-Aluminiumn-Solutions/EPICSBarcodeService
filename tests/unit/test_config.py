"""Configuration loading and validation."""

from __future__ import annotations

import pytest

from barcode_service.config import ConfigurationError, Settings, load_settings


def test_defaults() -> None:
    settings = load_settings({})
    assert settings.port == 8000
    assert settings.host == "0.0.0.0"
    assert settings.log_format == "text"
    assert settings.max_value_length == 1024
    assert settings.cors_origins == ()


def test_environment_overrides() -> None:
    settings = load_settings(
        {
            "BARCODE_PORT": "9000",
            "BARCODE_LOG_FORMAT": "json",
            "BARCODE_LOG_LEVEL": "debug",
            "BARCODE_DOCS_ENABLED": "false",
            "BARCODE_ACCESS_LOG": "0",
            "BARCODE_MAX_SCALE": "10",
            "BARCODE_CORS_ORIGINS": "https://a.example, https://b.example",
            "BARCODE_CACHE_MAX_AGE": "0",
            "UNRELATED": "ignored",
        }
    )
    assert settings.port == 9000
    assert settings.log_format == "json"
    assert settings.log_level == "debug"
    assert settings.docs_enabled is False
    assert settings.access_log is False
    assert settings.max_scale == 10
    assert settings.cors_origins == ("https://a.example", "https://b.example")
    assert settings.cache_max_age == 0


@pytest.mark.parametrize(
    "env",
    [
        {"BARCODE_PORT": "abc"},
        {"BARCODE_PORT": "70000"},
        {"BARCODE_DOCS_ENABLED": "maybe"},
        {"BARCODE_LOG_FORMAT": "xml"},
        {"BARCODE_LOG_LEVEL": "LOUD"},
        {"BARCODE_MIN_SCALE": "5", "BARCODE_MAX_SCALE": "4"},
        {"BARCODE_MAX_HEIGHT": "50"},  # default_height 100 would exceed max
        {"BARCODE_MAX_IMAGE_PIXELS": "0"},
        {"BARCODE_MAX_WIDTH": "0"},
        {"BARCODE_WORKERS": "0"},
    ],
)
def test_invalid_environment_rejected(env: dict[str, str]) -> None:
    with pytest.raises(ConfigurationError):
        load_settings(env)


def test_summary_contains_all_fields() -> None:
    summary = Settings().summary()
    assert summary["port"] == 8000
    assert "max_image_pixels" in summary
