import re

AI_RULES = {
    "01": {"length": 14, "numeric": True},  # GTIN
    "10": {"variable": True},               # Batch/Lot
    "17": {"length": 6, "numeric": True},   # Expiry YYMMDD
    "21": {"variable": True},               # Serial
}

GS1_REGEX = re.compile(r"\((\d{2,4})\)([^\(]+)")


def parse_gs1(data: str):
    matches = GS1_REGEX.findall(data)

    if not matches:
        raise ValueError("Invalid GS1 format")

    parsed = {}

    for ai, value in matches:
        rule = AI_RULES.get(ai)

        if not rule:
            raise ValueError(f"Unsupported AI: {ai}")

        if rule.get("numeric") and not value.isdigit():
            raise ValueError(f"{ai} must be numeric")

        if "length" in rule and len(value) != rule["length"]:
            raise ValueError(f"{ai} must be length {rule['length']}")

        parsed[ai] = value

    return parsed


def gs1_to_code128(data: str):
    # Add FNC1 prefix for GS1
    return f"\xf1{data}"