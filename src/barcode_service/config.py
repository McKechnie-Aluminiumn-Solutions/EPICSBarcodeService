"""Environment-driven application settings.

All variables use the ``BARCODE_`` prefix. Values are read once at startup via
:func:`load_settings`; tests construct :class:`Settings` directly.
"""

from __future__ import annotations

import ipaddress
import os
from dataclasses import dataclass, field, fields

ENV_PREFIX = "BARCODE_"

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}


class ConfigurationError(ValueError):
    """Raised when an environment variable holds an unusable value."""


@dataclass(frozen=True)
class Settings:
    # Server
    host: str = "0.0.0.0"
    port: int = 8000
    workers: int = 1
    root_path: str = ""
    graceful_timeout: int = 10
    docs_enabled: bool = True
    cors_origins: tuple[str, ...] = field(default=())

    # Logging
    log_level: str = "INFO"
    log_format: str = "text"  # "text" or "json"
    access_log: bool = True

    # Generation limits
    max_value_length: int = 1024
    min_scale: int = 1
    max_scale: int = 20
    min_height: int = 10
    max_height: int = 1000
    default_height: int = 100
    max_width: int = 10_000
    max_image_pixels: int = 25_000_000

    # HTTP caching (seconds). 0 disables caching headers.
    cache_max_age: int = 3600

    # Reverse proxies whose X-Forwarded-* headers are trusted (IPs or CIDRs).
    trusted_proxies: tuple[str, ...] = field(default=("127.0.0.1",))

    # Diagnostics (read-only dashboard and API)
    diagnostics_enabled: bool = True
    diagnostics_history_limit: int = 100
    # Client networks allowed to read diagnostics (IPs or CIDRs). Empty = any
    # client, matching the service's existing trust model.
    diagnostics_allowed_networks: tuple[str, ...] = field(default=())

    def __post_init__(self) -> None:
        if not 1 <= self.port <= 65535:
            raise ConfigurationError("port must be between 1 and 65535")
        if self.workers < 1:
            raise ConfigurationError("workers must be at least 1")
        if self.log_format not in ("text", "json"):
            raise ConfigurationError("log_format must be 'text' or 'json'")
        if self.log_level.upper() not in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
            raise ConfigurationError(f"unsupported log_level {self.log_level!r}")
        if not 10 <= self.diagnostics_history_limit <= 10_000:
            raise ConfigurationError("diagnostics_history_limit must be between 10 and 10000")
        for name in ("trusted_proxies", "diagnostics_allowed_networks"):
            for entry in getattr(self, name):
                try:
                    ipaddress.ip_network(entry, strict=False)
                except ValueError as exc:
                    raise ConfigurationError(f"{name} entry {entry!r} is not an IP address or CIDR") from exc
        if self.max_value_length < 1:
            raise ConfigurationError("max_value_length must be at least 1")
        if not 1 <= self.min_scale <= self.max_scale:
            raise ConfigurationError("scale limits must satisfy 1 <= min_scale <= max_scale")
        if not 1 <= self.min_height <= self.default_height <= self.max_height:
            raise ConfigurationError(
                "height limits must satisfy 1 <= min_height <= default_height <= max_height"
            )
        if self.max_image_pixels < 1:
            raise ConfigurationError("max_image_pixels must be at least 1")
        if self.max_width < 1:
            raise ConfigurationError("max_width must be at least 1")
        if self.cache_max_age < 0:
            raise ConfigurationError("cache_max_age must not be negative")
        if self.graceful_timeout < 0:
            raise ConfigurationError("graceful_timeout must not be negative")

    def summary(self) -> dict[str, object]:
        """Settings as a plain dict suitable for logging (contains no secrets)."""
        return {f.name: getattr(self, f.name) for f in fields(self)}


def _parse_bool(name: str, raw: str) -> bool:
    value = raw.strip().lower()
    if value in _TRUE:
        return True
    if value in _FALSE:
        return False
    raise ConfigurationError(f"{name} must be a boolean (true/false), got {raw!r}")


def _parse_int(name: str, raw: str) -> int:
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be an integer, got {raw!r}") from exc


def _parse_csv(raw: str) -> tuple[str, ...]:
    return tuple(item.strip() for item in raw.split(",") if item.strip())


def load_settings(environ: dict[str, str] | None = None) -> Settings:
    """Build :class:`Settings` from ``BARCODE_*`` environment variables."""
    env = os.environ if environ is None else environ
    values: dict[str, object] = {}
    for f in fields(Settings):
        env_name = ENV_PREFIX + f.name.upper()
        raw = env.get(env_name)
        if raw is None:
            continue
        if f.type in ("bool", bool):
            values[f.name] = _parse_bool(env_name, raw)
        elif f.type in ("int", int):
            values[f.name] = _parse_int(env_name, raw)
        elif f.name in ("cors_origins", "trusted_proxies", "diagnostics_allowed_networks"):
            values[f.name] = _parse_csv(raw)
        else:
            values[f.name] = raw.strip()
    return Settings(**values)  # type: ignore[arg-type]
