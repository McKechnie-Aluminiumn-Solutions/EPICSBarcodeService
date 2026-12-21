"""Barcode generation orchestration: resolve, validate, limit, encode, render."""

from __future__ import annotations

import io
import logging
from dataclasses import replace

from PIL import Image

from ..config import Settings
from ..errors import (
    DimensionsTooSmallError,
    ImageTooLargeError,
    InvalidOptionError,
    InvalidValueError,
    ValueTooLongError,
)
from . import linear, matrix
from .models import BarcodeImage, EncodedSymbol, RenderOptions
from .registry import FormatSpec, resolve_format

logger = logging.getLogger("barcode_service.generation")

PNG_MEDIA_TYPE = "image/png"


def resolve_options(
    spec: FormatSpec,
    settings: Settings,
    scale: int | None,
    height: int | None,
    show_text: bool | None,
    width: int | None = None,
) -> RenderOptions:
    if scale is None:
        # Format defaults are advisory; clamp them to the configured range.
        resolved_scale = min(max(spec.default_scale, settings.min_scale), settings.max_scale)
    else:
        resolved_scale = scale
    if not settings.min_scale <= resolved_scale <= settings.max_scale:
        raise InvalidOptionError(
            f"scale must be between {settings.min_scale} and {settings.max_scale}.", param="scale"
        )
    if height is not None and not settings.min_height <= height <= settings.max_height:
        raise InvalidOptionError(
            f"height must be between {settings.min_height} and {settings.max_height}.",
            param="height",
        )
    if width is not None and not 1 <= width <= settings.max_width:
        raise InvalidOptionError(
            f"width must be between 1 and {settings.max_width}.", param="width"
        )
    # Linear symbologies always render to a concrete image height; matrix
    # symbologies keep their natural size unless a height is requested.
    if height is None and spec.kind == "linear":
        height = settings.default_height
    return RenderOptions(
        scale=resolved_scale,
        height=height,
        show_text=True if show_text is None else show_text,
        scale_explicit=scale is not None,
        width=width,
    )


def _requirements(symbol: EncodedSymbol, options: RenderOptions, scale: int) -> tuple[int, int]:
    """Minimum (width, height) the symbol needs at ``scale`` including quiet zones/text."""
    if symbol.kind == "linear":
        return linear.natural_width(symbol, scale), linear.minimum_height(scale, options.show_text)
    modules_w, modules_h = matrix.natural_modules(symbol)
    return modules_w * scale, modules_h * scale


def _too_small(
    param: str,
    requested: int,
    needed: int,
    options: RenderOptions,
    floor: int,
    min_scale: int,
    auto: bool,
    no_text_minimum: int | None,
) -> DimensionsTooSmallError:
    hint = f" (or {no_text_minimum} with text=false)" if no_text_minimum is not None else ""
    if auto:
        message = (
            f"{param}={requested} is too small for this barcode; it needs at least "
            f"{floor} pixels including quiet zones{hint}."
        )
    else:
        message = (
            f"{param}={requested} is too small for this barcode at scale={options.scale}; it needs at "
            f"least {needed} pixels including quiet zones{hint} (minimum {floor} pixels at scale={min_scale})."
        )
    return DimensionsTooSmallError(message, minimum=needed, param=param)


def _fit(symbol: EncodedSymbol, options: RenderOptions, settings: Settings, min_auto_scale: int) -> RenderOptions:
    """Choose the scale for the requested dimensions and reject infeasible requests.

    Auto scale (``scale`` omitted) is the largest integer in the configured
    range (never below the format's ``min_auto_scale``) whose symbol fits
    every requested dimension. It applies to matrix symbologies whenever a
    dimension is requested, and to linear symbologies when a width is
    requested (height alone does not change bar width). With an explicit or
    default scale the request must fit at that scale.
    """
    width, height = options.width, options.height
    auto = not options.scale_explicit and (
        width is not None or (symbol.kind == "matrix" and height is not None)
    )
    min_scale = max(settings.min_scale, min_auto_scale) if auto else settings.min_scale

    def fits(scale: int) -> bool:
        need_w, need_h = _requirements(symbol, options, scale)
        return (width is None or need_w <= width) and (height is None or need_h <= height)

    if auto:
        for scale in range(settings.max_scale, min_scale - 1, -1):
            if fits(scale):
                return replace(options, scale=scale)
        chosen = min_scale
    else:
        chosen = options.scale
        if fits(chosen):
            return options

    need_w, need_h = _requirements(symbol, options, chosen)
    floor_w, floor_h = _requirements(symbol, options, min_scale)
    if width is not None and need_w > width:
        raise _too_small("width", width, need_w, options, floor_w, min_scale, auto, None)
    assert height is not None
    no_text_minimum = None
    if symbol.kind == "linear" and options.show_text:
        no_text_minimum = linear.minimum_height(min_scale if auto else chosen, False)
    raise _too_small("height", height, need_h, options, floor_h, min_scale, auto, no_text_minimum)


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
    width: int | None = None,
) -> BarcodeImage:
    spec = resolve_format(format_name)
    if value == "":
        raise InvalidValueError("value must not be empty.")
    if len(value) > settings.max_value_length:
        raise ValueTooLongError(
            f"value exceeds the maximum length of {settings.max_value_length} characters."
        )
    options = resolve_options(spec, settings, scale, height, show_text, width)

    normalised = spec.validator(value)
    symbol = spec.encoder(normalised)
    options = _fit(symbol, options, settings, spec.min_auto_scale)

    if symbol.kind == "linear":
        estimated = linear.linear_dimensions(symbol, options)
    else:
        estimated = matrix.matrix_dimensions(symbol, options)
    _check_pixel_budget(*estimated, settings)

    image = linear.render_linear(symbol, options) if symbol.kind == "linear" else matrix.render_matrix(symbol, options)
    _check_pixel_budget(image.width, image.height, settings)
    for requested, actual, name in ((options.width, image.width, "width"), (options.height, image.height, "height")):
        if requested is not None and actual != requested:  # pragma: no cover - invariant
            raise RuntimeError(f"renderer produced {name}={actual}px, expected {requested}px")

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
