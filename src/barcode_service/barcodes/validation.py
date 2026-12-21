"""Symbology-specific value validation.

Each validator receives the raw value and returns the value to encode (which
may be normalised, e.g. with a computed check digit) or raises
:class:`InvalidValueError`.
"""

from __future__ import annotations

import re

from ..errors import InvalidValueError
from .gs1 import gs1_check_digit

_PRINTABLE_ASCII = re.compile(r"^[\x20-\x7e]+$")
_ASCII = re.compile(r"^[\x00-\x7f]+$")
_CODE39 = re.compile(r"^[A-Z0-9 \-.$/+%]+$")
_DIGITS = re.compile(r"^[0-9]+$")


def validate_code128(value: str) -> str:
    if not _PRINTABLE_ASCII.match(value):
        raise InvalidValueError("Code 128 values must contain printable ASCII characters only.")
    return value


def validate_code39(value: str) -> str:
    if not _CODE39.match(value):
        raise InvalidValueError(
            "Code 39 values may contain only uppercase letters, digits, space and - . $ / + %."
        )
    return value


def _validate_numeric_with_check(value: str, name: str, data_length: int) -> str:
    """Validate an EAN/UPC style value of ``data_length`` or ``data_length + 1`` digits."""
    if not _DIGITS.match(value) or len(value) not in (data_length, data_length + 1):
        raise InvalidValueError(
            f"{name} requires {data_length} digits (check digit computed) or "
            f"{data_length + 1} digits (check digit verified)."
        )
    if len(value) == data_length + 1:
        if gs1_check_digit(value[:-1]) != int(value[-1]):
            raise InvalidValueError(f"{name} check digit is invalid for '{value}'.")
        return value
    return value + str(gs1_check_digit(value))


def validate_ean13(value: str) -> str:
    return _validate_numeric_with_check(value, "EAN-13", 12)


def validate_ean8(value: str) -> str:
    return _validate_numeric_with_check(value, "EAN-8", 7)


def validate_upca(value: str) -> str:
    return _validate_numeric_with_check(value, "UPC-A", 11)


def validate_itf(value: str) -> str:
    if not _DIGITS.match(value):
        raise InvalidValueError("ITF values must contain digits only.")
    if len(value) % 2 != 0:
        raise InvalidValueError("ITF values must contain an even number of digits.")
    return value


def validate_text(value: str) -> str:
    """QR and PDF417 accept any text (encoded as UTF-8)."""
    return value


def validate_ascii(value: str) -> str:
    if not _ASCII.match(value):
        raise InvalidValueError("Data Matrix values must contain ASCII characters only.")
    return value
