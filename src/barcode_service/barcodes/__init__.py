"""Barcode generation package.

Public API: :func:`generate_barcode`, :func:`resolve_format`, :data:`FORMATS`.
"""

from .models import BarcodeImage, RenderOptions
from .registry import FORMATS, FormatSpec, all_format_identifiers, format_names, resolve_format
from .service import generate_barcode

__all__ = [
    "FORMATS",
    "BarcodeImage",
    "FormatSpec",
    "RenderOptions",
    "all_format_identifiers",
    "format_names",
    "generate_barcode",
    "resolve_format",
]
