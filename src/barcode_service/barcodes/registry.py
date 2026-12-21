"""Registry of supported symbologies and alias resolution."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from ..errors import UnsupportedFormatError
from . import linear, matrix, validation
from .models import EncodedSymbol, FormatKind


@dataclass(frozen=True)
class FormatSpec:
    name: str
    display_name: str
    kind: FormatKind
    description: str
    value_rules: str
    default_scale: int
    validator: Callable[[str], str]
    encoder: Callable[[str], EncodedSymbol]
    aliases: tuple[str, ...] = field(default=())
    # Smallest scale automatic fitting may choose when a dimension is requested;
    # an explicit ``scale`` is not constrained by it.
    min_auto_scale: int = 1

    @property
    def supports_text(self) -> bool:
        return self.kind == "linear"


FORMATS: tuple[FormatSpec, ...] = (
    FormatSpec(
        name="code128",
        display_name="Code 128",
        kind="linear",
        description="High-density linear symbology for general purpose alphanumeric data.",
        value_rules="1 or more printable ASCII characters (0x20-0x7E).",
        default_scale=3,
        validator=validation.validate_code128,
        encoder=linear.encode_code128,
        aliases=("code-128", "code_128"),
    ),
    FormatSpec(
        name="code39",
        display_name="Code 39",
        kind="linear",
        description="Linear symbology widely used in industrial and logistics labels.",
        value_rules="Uppercase letters, digits, space and the characters - . $ / + %.",
        default_scale=3,
        validator=validation.validate_code39,
        encoder=linear.encode_code39,
        aliases=("code-39", "code_39"),
    ),
    FormatSpec(
        name="ean13",
        display_name="EAN-13",
        kind="linear",
        description="International retail product barcode (GTIN-13).",
        value_rules="12 digits (check digit computed) or 13 digits (check digit verified).",
        default_scale=3,
        validator=validation.validate_ean13,
        encoder=linear.encode_ean13,
        aliases=("ean", "ean-13", "ean_13", "gtin13", "gtin-13"),
    ),
    FormatSpec(
        name="ean8",
        display_name="EAN-8",
        kind="linear",
        description="Short retail product barcode for small packages (GTIN-8).",
        value_rules="7 digits (check digit computed) or 8 digits (check digit verified).",
        default_scale=3,
        validator=validation.validate_ean8,
        encoder=linear.encode_ean8,
        aliases=("ean-8", "ean_8", "gtin8", "gtin-8"),
    ),
    FormatSpec(
        name="upca",
        display_name="UPC-A",
        kind="linear",
        description="North American retail product barcode (GTIN-12).",
        value_rules="11 digits (check digit computed) or 12 digits (check digit verified).",
        default_scale=3,
        validator=validation.validate_upca,
        encoder=linear.encode_upca,
        aliases=("upc", "upc-a", "upc_a", "gtin12", "gtin-12"),
    ),
    FormatSpec(
        name="itf",
        display_name="Interleaved 2 of 5",
        kind="linear",
        description="Numeric linear symbology used on cartons and logistics labels (ITF-14).",
        value_rules="An even number of digits.",
        default_scale=3,
        validator=validation.validate_itf,
        encoder=linear.encode_itf,
        aliases=("interleaved2of5", "i2of5", "itf-14", "itf14"),
    ),
    FormatSpec(
        name="gs1-128",
        display_name="GS1-128",
        kind="linear",
        description="Code 128 carrying GS1 application identifiers with FNC1 separators.",
        value_rules=(
            "Bracketed application identifiers, e.g. (01)09501101530003(17)261231(10)LOT42. "
            "GTIN/SSCC/GLN check digits are verified."
        ),
        default_scale=3,
        validator=validation.validate_code128,
        encoder=linear.encode_gs1_128,
        aliases=("gs1", "gs1_128", "gs1128", "ean128", "ean-128", "ucc128"),
    ),
    FormatSpec(
        name="qr",
        display_name="QR Code",
        kind="matrix",
        description="Two-dimensional matrix symbology with error correction level M.",
        value_rules="Any text (UTF-8); capacity depends on content, roughly up to 2,900 bytes.",
        default_scale=8,
        validator=validation.validate_text,
        encoder=matrix.encode_qr,
        aliases=("qrcode", "qr-code", "qr_code"),
    ),
    FormatSpec(
        name="datamatrix",
        display_name="Data Matrix",
        kind="matrix",
        description="Compact two-dimensional matrix symbology (ECC200).",
        value_rules="ASCII characters only; roughly up to 1,500 characters.",
        default_scale=8,
        validator=validation.validate_ascii,
        encoder=matrix.encode_datamatrix,
        aliases=("data-matrix", "data_matrix", "dm"),
    ),
    FormatSpec(
        name="pdf417",
        display_name="PDF417",
        kind="matrix",
        description="Stacked linear symbology used on documents and shipping labels.",
        value_rules="Any text (UTF-8); roughly up to 1,000 characters depending on content.",
        default_scale=3,
        validator=validation.validate_text,
        encoder=matrix.encode_pdf417,
        aliases=("pdf-417", "pdf_417"),
        # Short PDF417 symbols at 1 px per module are below reliable reader resolution.
        min_auto_scale=2,
    ),
)

_BY_NAME: dict[str, FormatSpec] = {}
for _spec in FORMATS:
    _BY_NAME[_spec.name] = _spec
    for _alias in _spec.aliases:
        _BY_NAME[_alias] = _spec


def format_names() -> list[str]:
    return [spec.name for spec in FORMATS]


def all_format_identifiers() -> list[str]:
    return sorted(_BY_NAME)


def resolve_format(name: str) -> FormatSpec:
    key = name.strip().lower()
    spec = _BY_NAME.get(key)
    if spec is None:
        raise UnsupportedFormatError(
            f"Unsupported barcode format '{name}'. Supported formats: {', '.join(format_names())}."
        )
    return spec
