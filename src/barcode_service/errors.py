"""Error types and the consistent JSON error contract.

Every error response has the shape::

    {"error": {"code": "<machine_code>", "message": "<human text>", "param": "<optional>"},
     "request_id": "<id>"}
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .logging_config import request_id_var

logger = logging.getLogger("barcode_service.errors")


class BarcodeError(Exception):
    """Base class for request-attributable barcode errors (HTTP 400)."""

    code = "invalid_request"
    status_code = 400

    def __init__(self, message: str, param: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.param = param


class UnsupportedFormatError(BarcodeError):
    code = "unsupported_format"

    def __init__(self, message: str) -> None:
        super().__init__(message, param="format")


class InvalidValueError(BarcodeError):
    code = "invalid_value"

    def __init__(self, message: str) -> None:
        super().__init__(message, param="value")


class ValueTooLongError(BarcodeError):
    code = "value_too_long"

    def __init__(self, message: str) -> None:
        super().__init__(message, param="value")


class InvalidOptionError(BarcodeError):
    code = "invalid_parameter"


class ImageTooLargeError(BarcodeError):
    code = "image_too_large"


class DimensionsTooSmallError(BarcodeError):
    """Requested image size cannot hold a valid symbol with its quiet zones."""

    code = "dimensions_too_small"

    def __init__(self, message: str, minimum: int, param: str = "height") -> None:
        super().__init__(message, param=param)
        self.minimum = minimum


def _request_id(request: Request | None) -> str:
    if request is not None:
        from_scope = request.scope.get("state", {}).get("request_id")
        if from_scope:
            return str(from_scope)
    return request_id_var.get()


def error_response(
    status_code: int,
    code: str,
    message: str,
    param: str | None = None,
    request: Request | None = None,
) -> JSONResponse:
    body: dict[str, object] = {"code": code, "message": message}
    if param:
        body["param"] = param
    request_id = _request_id(request)
    if request is not None:
        # Lets the middleware attach the error code to the diagnostics record.
        request.scope.setdefault("state", {})["error_code"] = code
    return JSONResponse(
        status_code=status_code,
        content={"error": body, "request_id": request_id},
        headers={"X-Request-ID": request_id},
    )


def _describe_validation_error(exc: RequestValidationError) -> tuple[str, str, str | None]:
    errors = exc.errors()
    if not errors:
        return "invalid_parameter", "Invalid request.", None
    first = errors[0]
    loc = [str(part) for part in first.get("loc", ()) if part not in ("query", "path", "body")]
    param = ".".join(loc) if loc else None
    if first.get("type") == "missing":
        return "missing_parameter", f"Missing required parameter '{param}'.", param
    detail = first.get("msg", "Invalid value.")
    return "invalid_parameter", f"Invalid value for parameter '{param}': {detail}", param


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(BarcodeError)
    async def _barcode_error(request: Request, exc: BarcodeError) -> JSONResponse:
        return error_response(exc.status_code, exc.code, exc.message, exc.param, request)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        code, message, param = _describe_validation_error(exc)
        return error_response(400, code, message, param, request)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {403: "forbidden", 404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
        message = exc.detail if isinstance(exc.detail, str) else "Request failed."
        response = error_response(exc.status_code, code, message, request=request)
        if exc.headers:
            response.headers.update(exc.headers)
        return response

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        token = request_id_var.set(_request_id(request))
        try:
            logger.exception("unhandled error: %s", exc.__class__.__name__)
        finally:
            request_id_var.reset(token)
        return error_response(500, "internal_error", "Internal server error.", request=request)
