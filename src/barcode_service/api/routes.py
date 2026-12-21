"""Barcode image endpoints."""

from __future__ import annotations

import base64
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response

from ..barcodes import FORMATS, BarcodeImage, all_format_identifiers, generate_barcode
from ..config import Settings
from .schemas import Base64ImageResponse, ErrorResponse, FormatInfo, FormatsResponse, LegacyTypesResponse

router = APIRouter()

_ERROR_RESPONSES = {400: {"model": ErrorResponse, "description": "Invalid request"}}
_IMAGE_RESPONSE = {
    200: {
        "content": {"image/png": {}},
        "description": "PNG barcode image",
    },
    **_ERROR_RESPONSES,
}

ValueParam = Annotated[
    str,
    Query(description="Data to encode.", examples=["EPICS-0001"]),
]
FormatParam = Annotated[
    str,
    Query(description="Barcode symbology name or alias (see /formats).", examples=["code128"]),
]
ScaleParam = Annotated[
    int | None,
    Query(description="Pixels per module (narrow bar width or matrix cell size). Defaults per format."),
]
HeightParam = Annotated[
    int | None,
    Query(
        description=(
            "Exact pixel height of the delivered image (margins and text included). "
            "Linear symbologies default to 100; matrix symbologies default to their natural size."
        )
    ),
]
WidthParam = Annotated[
    int | None,
    Query(
        description=(
            "Exact pixel width of the delivered image (quiet zones included). When omitted the "
            "width follows from the data and scale. When given without scale, the largest "
            "module size that fits is used and spare columns are white margin."
        )
    ),
]
TextParam = Annotated[
    bool,
    Query(description="Render the human-readable text under linear barcodes."),
]


def _settings(request: Request) -> Settings:
    return request.app.state.settings


def _image_response(image: BarcodeImage, settings: Settings) -> Response:
    headers = {
        "Content-Disposition": f'inline; filename="{image.format}.png"',
        "X-Barcode-Format": image.format,
        "X-Image-Width": str(image.width),
        "X-Image-Height": str(image.height),
    }
    if settings.cache_max_age > 0:
        headers["Cache-Control"] = f"public, max-age={settings.cache_max_age}, immutable"
    else:
        headers["Cache-Control"] = "no-store"
    return Response(content=image.data, media_type=image.media_type, headers=headers)


@router.get(
    "/barcode",
    summary="Generate a barcode image",
    response_class=Response,
    responses=_IMAGE_RESPONSE,
    tags=["barcodes"],
)
def get_barcode(
    request: Request,
    value: ValueParam,
    format: FormatParam = "code128",
    scale: ScaleParam = None,
    width: WidthParam = None,
    height: HeightParam = None,
    text: TextParam = True,
) -> Response:
    """Return a PNG image for ``value`` encoded with the requested ``format``.

    Suitable for direct use in HTML ``<img>`` elements and reporting tools.
    """
    settings = _settings(request)
    image = generate_barcode(
        value, format, settings, scale=scale, width=width, height=height, show_text=text
    )
    return _image_response(image, settings)


def _legacy_scale(width: int | None) -> int | None:
    # The legacy API expressed size as an approximate pixel width; map it to a
    # module scale so that width=300 (the legacy default) yields scale=3.
    if width is None:
        return None
    return max(1, round(width / 100))


@router.get(
    "/generate",
    summary="Generate a barcode image (legacy-compatible route)",
    response_class=Response,
    responses={**_IMAGE_RESPONSE, 200: {"content": {"image/png": {}, "application/json": {"schema": Base64ImageResponse.model_json_schema()}}, "description": "PNG image, or JSON when output_format=base64"}},
    tags=["barcodes"],
)
def legacy_generate(
    request: Request,
    data: Annotated[str, Query(description="Data to encode (legacy name for 'value').")],
    type: Annotated[str | None, Query(description="Barcode format (legacy name).")] = None,
    barcode_type: Annotated[str | None, Query(description="Barcode format (alternative legacy name).")] = None,
    width: Annotated[int | None, Query(description="Approximate width hint; mapped to scale = round(width / 100). Not the final image width.")] = None,
    height: HeightParam = None,
    output_format: Annotated[str, Query(description="'image' for PNG (default) or 'base64' for JSON.")] = "image",
) -> Response:
    """Compatibility route preserving the experimental ``/generate`` contract.

    Differences from the experimental service: unknown formats are rejected
    with HTTP 400 instead of silently falling back to Code 128.
    """
    settings = _settings(request)
    format_name = type or barcode_type or "code128"
    image = generate_barcode(
        data, format_name, settings, scale=_legacy_scale(width), height=height, show_text=True
    )
    if output_format.lower() == "base64":
        payload = Base64ImageResponse(
            image=base64.b64encode(image.data).decode("ascii"),
            media_type=image.media_type,
            width=image.width,
            height=image.height,
            format=image.format,
        )
        return Response(content=payload.model_dump_json(), media_type="application/json")
    return _image_response(image, settings)


@router.get("/formats", response_model=FormatsResponse, summary="List supported barcode formats", tags=["metadata"])
def list_formats() -> FormatsResponse:
    return FormatsResponse(
        formats=[
            FormatInfo(
                name=spec.name,
                display_name=spec.display_name,
                kind=spec.kind,
                aliases=list(spec.aliases),
                description=spec.description,
                value_rules=spec.value_rules,
                default_scale=spec.default_scale,
                supports_text=spec.supports_text,
            )
            for spec in FORMATS
        ]
    )


@router.get("/types", response_model=LegacyTypesResponse, summary="List supported format identifiers (legacy route)", tags=["metadata"])
def legacy_types() -> LegacyTypesResponse:
    return LegacyTypesResponse(supported_types=all_format_identifiers())


# HEAD support for image routes (browsers and reporting tools probe with HEAD).
# Registered separately so the OpenAPI document keeps a single GET operation.
router.add_api_route("/barcode", get_barcode, methods=["HEAD"], include_in_schema=False)
router.add_api_route("/generate", legacy_generate, methods=["HEAD"], include_in_schema=False)
