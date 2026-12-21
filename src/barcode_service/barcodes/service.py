"""Barcode generation orchestration: resolve, validate, limit, encode, render."""

from __future__ import annotations

import io
import logging

from PIL import Image

from ..config import Settings
from ..errors import ImageTooLargeError, InvalidOptionError, InvalidValueError, ValueTooLongError
from . import linear, matrix
from .models import BarcodeImage, RenderOptions
from .registry import FormatSpec, resolve_format

logger = logging.getLogger("barcode_service.generation")

PNG_MEDIA_TYPE = "image/png"


def resolve_options(
    spec: FormatSpec,
    settings: Settings,
    scale: int | None,
    height: int | None,
    show_text: bool | None,
) -> RenderOptions:
    resolved_scale = spec.default_scale if scale is None else scale
    if not settings.min_scale <= resolved_scale <= settings.max_scale:
        raise InvalidOptionError(
            f"scale must be between {settings.min_scale} and {settings.max_scale}.", param="scale"
        )
    resolved_height = settings.default_height if height is None else height
    if not settings.min_height <= resolved_height <= settings.max_height:
        raise InvalidOptionError(
            f"height must be between {settings.min_height} and {settings.max_height}.",
            param="height",
        )
    return RenderOptions(
        scale=resolved_scale,
        height=resolved_height,
        show_text=True if show_text is None else show_text,
    )


def _check_pixel_budget(width: int, height: int, settings: Settings) -> None:
    if width * height > settings.max_image_pixels:
        raise ImageTooLargeError(
            f"The requested image would be {width}x{height} pixels, exceeding the limit of "
            f"{settings.max_image_pixels} pixels. Reduce scale, height or value length."
        )


def generate_barcode(
    value: str,
    format_name: str,
    settings: Settings,
    *,
    scale: int | None = None,
    height: int | None = None,
    show_text: bool | None = None,
) -> BarcodeImage:
    spec = resolve_format(format_name)
    if value == "":
        raise InvalidValueError("value must not be empty.")
    if len(value) > settings.max_value_length:
        raise ValueTooLongError(
            f"value exceeds the maximum length of {settings.max_value_length} characters."
        )
    options = resolve_options(spec, settings, scale, height, show_text)

    normalised = spec.validator(value)
    symbol = spec.encoder(normalised)

    if symbol.kind == "linear":
        estimated = linear.linear_dimensions(symbol, options)
    else:
        estimated = matrix.matrix_dimensions(symbol, options)
    _check_pixel_budget(*estimated, settings)

    image = linear.render_linear(symbol, options) if symbol.kind == "linear" else matrix.render_matrix(symbol, options)
    _check_pixel_budget(image.width, image.height, settings)

    data = encode_png(image)
    logger.debug(
        "generated barcode",
        extra={"format": spec.name, "width": image.width, "height": image.height, "bytes": len(data)},
    )
    return BarcodeImage(
        data=data,
        media_type=PNG_MEDIA_TYPE,
        width=image.width,
        height=image.height,
        format=spec.name,
    )


def encode_png(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
