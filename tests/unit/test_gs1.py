"""GS1 element-string parsing."""

from __future__ import annotations

import pytest

from barcode_service.barcodes.gs1 import FNC1, gs1_check_digit, parse_gs1
from barcode_service.errors import InvalidValueError


@pytest.mark.parametrize(
    ("digits", "expected"),
    [("590123412345", 7), ("0950110153000", 3), ("00123456789012345", 2), ("1234567", 0)],
)
def test_check_digit(digits: str, expected: int) -> None:
    assert gs1_check_digit(digits) == expected


def test_fixed_length_elements_need_no_separator() -> None:
    data = parse_gs1("(01)09501101530003(17)261231")
    assert data.code128_payload == "0109501101530003" + "17261231"
    assert data.human_readable == "(01)09501101530003(17)261231"


def test_variable_length_element_gets_fnc1_separator_unless_last() -> None:
    data = parse_gs1("(10)LOT1(17)261231(21)SER1")
    assert data.code128_payload == "10LOT1" + FNC1 + "17261231" + "21SER1"


def test_measure_ais_with_decimal_indicator() -> None:
    data = parse_gs1("(3103)001250")
    assert data.elements[0].rule.fixed is True
    assert data.code128_payload == "3103001250"


def test_internal_ais() -> None:
    data = parse_gs1("(91)INTERNAL-REF(92)Second")
    assert data.code128_payload == "91INTERNAL-REF" + FNC1 + "92Second"


@pytest.mark.parametrize(
    "value",
    ["", "01", "(01)", "(1)123", "(01)0950110153000", "(01)09501101530003(", "(00)00000000000000000X", "(10)LOT(1"],
)
def test_malformed_strings_rejected(value: str) -> None:
    with pytest.raises(InvalidValueError):
        parse_gs1(value)
