"""Data structures shared across the barcode package."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

FormatKind = Literal["linear", "matrix"]


@dataclass(frozen=True)
class RenderOptions:
    """Resolved, validated rendering options.

    ``scale`` is pixels per module (narrow bar width for linear symbologies,
    module size for matrix symbologies). ``height`` is the bar height in pixels
    and ``show_text`` controls the human-readable interpretation line; both are
    ignored by matrix symbologies.
    """

    scale: int
    height: int
    show_text: bool


@dataclass(frozen=True)
class EncodedSymbol:
    """A symbology-encoded value, before rasterisation."""

    # Linear: one string of '1'/'0' modules. Matrix: list of rows of 0/1 ints.
    pattern: str | list[list[int]]
    text: str | None  # human readable interpretation (linear only)
    kind: FormatKind
    # Matrix only: vertical stretch factor per module row (PDF417 uses 3).
    row_ratio: int = 1
    quiet_zone_modules: int = 10

    @property
    def module_width(self) -> int:
        if isinstance(self.pattern, str):
            return len(self.pattern)
        return len(self.pattern[0]) if self.pattern else 0

    @property
    def module_height(self) -> int:
        if isinstance(self.pattern, str):
            return 1
        return len(self.pattern)


@dataclass(frozen=True)
class BarcodeImage:
    data: bytes
    media_type: str
    width: int
    height: int
    format: str
