"""Matrix (2D) symbologies: QR Code, Data Matrix and PDF417.

Each encoder produces a module grid (rows of 0/1) which is rasterised by
:func:`render_matrix` with an exact integer pixel size per module.
"""

from __future__ import annotations

import pdf417gen
import qrcode
import qrcode.constants
from PIL import Image
from ppf.datamatrix import DataMatrix
from qrcode.exceptions import DataOverflowError

from ..errors import InvalidValueError
from .models import EncodedSymbol, RenderOptions

QR_QUIET_ZONE = 4
DATAMATRIX_QUIET_ZONE = 2
PDF417_QUIET_ZONE = 2
PDF417_ROW_RATIO = 3
PDF417_MAX_COLUMNS = 6
PDF417_SECURITY_LEVEL = 2


def encode_qr(value: str) -> EncodedSymbol:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=1,
        border=0,
    )
    qr.add_data(value)
    try:
        qr.make(fit=True)
    except DataOverflowError as exc:
        raise InvalidValueError("Value is too long to encode as a QR Code.") from exc
    rows = [[1 if cell else 0 for cell in row] for row in qr.get_matrix()]
    return EncodedSymbol(rows, None, "matrix", quiet_zone_modules=QR_QUIET_ZONE)


def encode_datamatrix(value: str) -> EncodedSymbol:
    # Characters are restricted to ASCII by the validator, so an encoder
    # failure here means the data exceeds the largest (144x144) symbol.
    try:
        matrix = DataMatrix(value).matrix
    except (ValueError, IndexError, KeyError) as exc:
        raise InvalidValueError("Value is too long to encode as a Data Matrix symbol.") from exc
    if not matrix:
        raise InvalidValueError("Value is too long to encode as a Data Matrix symbol.")
    rows = [[1 if cell else 0 for cell in row] for row in matrix]
    return EncodedSymbol(rows, None, "matrix", quiet_zone_modules=DATAMATRIX_QUIET_ZONE)


def encode_pdf417(value: str) -> EncodedSymbol:
    codes = None
    last_error: ValueError | None = None
    # pdf417gen requires at least three rows; short values need fewer columns.
    for columns in range(PDF417_MAX_COLUMNS, 0, -1):
        try:
            codes = pdf417gen.encode(value, columns=columns, security_level=PDF417_SECURITY_LEVEL)
            break
        except ValueError as exc:
            last_error = exc
            if "Minimum is 3 rows" not in str(exc):
                break
    if codes is None:
        message = "Value cannot be encoded as PDF417."
        if last_error is not None and "too long" in str(last_error).lower():
            message = "Value is too long to encode as PDF417."
        raise InvalidValueError(message) from last_error

    width_modules = len(codes[0]) * 17 + 1
    rows: list[list[int]] = []
    for row in codes:
        bits: list[int] = []
        for value_word in row:
            bits.extend(1 if digit == "1" else 0 for digit in format(value_word, "b"))
        bits.extend([0] * (width_modules - len(bits)))
        rows.append(bits)
    return EncodedSymbol(
        rows, None, "matrix", row_ratio=PDF417_ROW_RATIO, quiet_zone_modules=PDF417_QUIET_ZONE
    )


def natural_modules(symbol: EncodedSymbol) -> tuple[int, int]:
    """Symbol size in modules including quiet zones (width, height)."""
    quiet = symbol.quiet_zone_modules
    return (
        symbol.module_width + 2 * quiet,
        symbol.module_height * symbol.row_ratio + 2 * quiet,
    )


def matrix_dimensions(symbol: EncodedSymbol, options: RenderOptions) -> tuple[int, int]:
    """Exact output size for the given options.

    Each requested dimension is honoured exactly. An unrequested dimension is
    the symbol's natural size at ``scale``, except that square symbologies
    (QR, Data Matrix) given only one dimension get a square canvas of that
    size. Callers must have verified that the symbol fits (``service._fit``).
    """
    modules_w, modules_h = natural_modules(symbol)
    natural_w = modules_w * options.scale
    natural_h = modules_h * options.scale
    width, height = options.width, options.height
    if width is None and height is None:
        return natural_w, natural_h
    if width is None:
        width = height if symbol.is_square else natural_w
    if height is None:
        height = width if symbol.is_square else natural_h
    return max(width, natural_w), max(height, natural_h)


def render_matrix(symbol: EncodedSymbol, options: RenderOptions) -> Image.Image:
    """Rasterise with an integer pixel size per module, centred on the output canvas."""
    assert isinstance(symbol.pattern, list)
    quiet = symbol.quiet_zone_modules
    cols = symbol.module_width
    rows = symbol.module_height
    base = Image.new("1", (cols + 2 * quiet, rows * symbol.row_ratio + 2 * quiet), 1)
    pixels = base.load()
    for y, row in enumerate(symbol.pattern):
        for x, cell in enumerate(row):
            if cell:
                for dy in range(symbol.row_ratio):
                    pixels[x + quiet, y * symbol.row_ratio + quiet + dy] = 0
    if options.scale != 1:
        base = base.resize(
            (base.width * options.scale, base.height * options.scale),
            resample=Image.Resampling.NEAREST,
        )

    canvas_w, canvas_h = matrix_dimensions(symbol, options)
    if (canvas_w, canvas_h) == base.size:
        return base
    canvas = Image.new("1", (canvas_w, canvas_h), 1)
    canvas.paste(base, ((canvas_w - base.width) // 2, (canvas_h - base.height) // 2))
    return canvas
