"""GS1 element-string handling for GS1-128.

Input uses the conventional human-readable bracket notation, e.g.
``(01)09501101530003(17)261231(10)ABC123``. The parser validates each
Application Identifier (AI) against a table of common AIs, checks GTIN/SSCC
check digits, and produces the Code 128 payload with FNC1 separators after
variable-length elements that are not the final element.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..errors import InvalidValueError

FNC1 = "\xf1"

# GS1 General Specifications character set 82 (CSET 82), excluding brackets
# which are reserved for the human-readable notation.
_CSET82 = re.compile(r"^[A-Za-z0-9!\"%&'*+,\-./:;<=>?_ ]+$")
_ELEMENT = re.compile(r"\((\d{2,4})\)([^()]*)")
_NOTATION = re.compile(r"^(\(\d{2,4}\)[^()]*)+$")


@dataclass(frozen=True)
class AIRule:
    name: str
    min_length: int
    max_length: int
    numeric: bool
    fixed: bool  # fixed-length AIs need no FNC1 separator
    check_digit: bool = False


def _fixed(name: str, length: int, numeric: bool = True, check_digit: bool = False) -> AIRule:
    return AIRule(name, length, length, numeric, fixed=True, check_digit=check_digit)


def _variable(name: str, max_length: int, numeric: bool = False) -> AIRule:
    return AIRule(name, 1, max_length, numeric, fixed=False)


# Exact-match AIs.
AI_RULES: dict[str, AIRule] = {
    "00": _fixed("SSCC", 18, check_digit=True),
    "01": _fixed("GTIN", 14, check_digit=True),
    "02": _fixed("GTIN of contained trade items", 14, check_digit=True),
    "10": _variable("Batch or lot number", 20),
    "11": _fixed("Production date (YYMMDD)", 6),
    "12": _fixed("Due date (YYMMDD)", 6),
    "13": _fixed("Packaging date (YYMMDD)", 6),
    "15": _fixed("Best before date (YYMMDD)", 6),
    "16": _fixed("Sell by date (YYMMDD)", 6),
    "17": _fixed("Expiration date (YYMMDD)", 6),
    "20": _fixed("Internal product variant", 2),
    "21": _variable("Serial number", 20),
    "22": _variable("Consumer product variant", 20),
    "30": _variable("Variable count", 8, numeric=True),
    "37": _variable("Count of trade items", 8, numeric=True),
    "240": _variable("Additional product identification", 30),
    "241": _variable("Customer part number", 30),
    "242": _variable("Made-to-order variation number", 6, numeric=True),
    "250": _variable("Secondary serial number", 30),
    "251": _variable("Reference to source entity", 30),
    "253": _variable("Global Document Type Identifier", 30),
    "254": _variable("GLN extension component", 20),
    "400": _variable("Customer purchase order number", 30),
    "401": _variable("Global Identification Number for Consignment", 30),
    "402": _fixed("Global Shipment Identification Number", 17),
    "403": _variable("Routing code", 30),
    "410": _fixed("Ship to GLN", 13, check_digit=True),
    "411": _fixed("Bill to GLN", 13, check_digit=True),
    "412": _fixed("Purchased from GLN", 13, check_digit=True),
    "413": _fixed("Ship for GLN", 13, check_digit=True),
    "414": _fixed("Physical location GLN", 13, check_digit=True),
    "415": _fixed("Invoicing party GLN", 13, check_digit=True),
    "420": _variable("Ship to postal code", 20),
    "8003": _variable("Global Returnable Asset Identifier", 30),
    "8004": _variable("Global Individual Asset Identifier", 30),
    "8005": _fixed("Price per unit of measure", 6),
    "8008": _variable("Date and time of production", 12, numeric=True),
    "8018": _fixed("Global Service Relation Number", 18, check_digit=True),
    "8020": _variable("Payment slip reference number", 25),
    "8200": _variable("Extended packaging URL", 70),
    "90": _variable("Mutually agreed information", 30),
}

# Internal AIs 91-99.
for _ai in range(91, 100):
    AI_RULES[str(_ai)] = _variable("Company internal information", 90)

# Measures 310n-316n, 320n-329n, 330n-337n, 340n-349n, 350n-357n, 360n-369n
# (trade/logistic measures with decimal point indicator n = 0-5).
_MEASURE_PREFIXES = (
    *(f"31{i}" for i in range(0, 7)),
    *(f"32{i}" for i in range(0, 10)),
    *(f"33{i}" for i in range(0, 8)),
    *(f"34{i}" for i in range(0, 10)),
    *(f"35{i}" for i in range(0, 8)),
    *(f"36{i}" for i in range(0, 10)),
)
for _prefix in _MEASURE_PREFIXES:
    for _n in range(0, 6):
        AI_RULES[f"{_prefix}{_n}"] = _fixed("Measure", 6)
# Country of origin and related 42x fixed AIs.
AI_RULES["422"] = _fixed("Country of origin", 3)


def gs1_check_digit(digits: str) -> int:
    """Standard GS1 mod-10 check digit for a digit string (without check digit)."""
    total = 0
    for position, char in enumerate(reversed(digits)):
        weight = 3 if position % 2 == 0 else 1
        total += int(char) * weight
    return (10 - total % 10) % 10


@dataclass(frozen=True)
class GS1Element:
    ai: str
    value: str
    rule: AIRule


@dataclass(frozen=True)
class GS1Data:
    elements: tuple[GS1Element, ...]

    @property
    def human_readable(self) -> str:
        return "".join(f"({e.ai}){e.value}" for e in self.elements)

    @property
    def code128_payload(self) -> str:
        """Payload for a Code 128 encoder (without the leading FNC1)."""
        parts: list[str] = []
        last = len(self.elements) - 1
        for index, element in enumerate(self.elements):
            parts.append(element.ai + element.value)
            if not element.rule.fixed and index != last:
                parts.append(FNC1)
        return "".join(parts)


def parse_gs1(value: str) -> GS1Data:
    if not _NOTATION.match(value):
        raise InvalidValueError(
            "GS1-128 values must use bracket notation such as (01)09501101530003(10)LOT1."
        )
    elements: list[GS1Element] = []
    seen: set[str] = set()
    for ai, data in _ELEMENT.findall(value):
        rule = AI_RULES.get(ai)
        if rule is None:
            raise InvalidValueError(f"Unsupported GS1 application identifier ({ai}).")
        if ai in seen:
            raise InvalidValueError(f"GS1 application identifier ({ai}) appears more than once.")
        seen.add(ai)
        if not data:
            raise InvalidValueError(f"GS1 AI ({ai}) {rule.name} has no value.")
        if rule.numeric and not data.isdigit():
            raise InvalidValueError(f"GS1 AI ({ai}) {rule.name} must be numeric.")
        if not rule.numeric and not _CSET82.match(data):
            raise InvalidValueError(f"GS1 AI ({ai}) {rule.name} contains unsupported characters.")
        if rule.fixed and len(data) != rule.max_length:
            raise InvalidValueError(
                f"GS1 AI ({ai}) {rule.name} must be exactly {rule.max_length} characters."
            )
        if not rule.fixed and len(data) > rule.max_length:
            raise InvalidValueError(
                f"GS1 AI ({ai}) {rule.name} must be at most {rule.max_length} characters."
            )
        if rule.check_digit and gs1_check_digit(data[:-1]) != int(data[-1]):
            raise InvalidValueError(f"GS1 AI ({ai}) {rule.name} has an invalid check digit.")
        elements.append(GS1Element(ai, data, rule))
    return GS1Data(tuple(elements))
