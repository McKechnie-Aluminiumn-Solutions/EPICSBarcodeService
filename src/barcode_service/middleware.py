"""Pure ASGI middleware: client identity, request-id correlation, access logging
and diagnostics accounting."""

from __future__ import annotations

import ipaddress
import logging
import re
import time
from collections.abc import Iterable
from ipaddress import IPv4Network, IPv6Network
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .diagnostics import Caller, DiagnosticsCollector, is_workload_path
from .logging_config import request_id_var

logger = logging.getLogger("barcode_service.access")

_SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")

# Response headers copied (by their short name) into the transaction detail.
_DETAIL_HEADERS = {
    "x-barcode-format": "format",
    "x-image-width": "width",
    "x-image-height": "height",
}

Networks = tuple[IPv4Network | IPv6Network, ...]


def parse_networks(entries: Iterable[str]) -> Networks:
    return tuple(ipaddress.ip_network(entry, strict=False) for entry in entries)


def ip_in_networks(ip: str, networks: Networks) -> bool:
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(address in network for network in networks)


def resolve_caller(scope: Scope, trusted_proxies: Networks) -> Caller:
    """Identify the caller without trusting forwarding headers from strangers.

    The TCP peer is authoritative. Only when the peer is a configured trusted
    proxy is ``X-Forwarded-For`` consulted; the right-most address that is not
    itself a trusted proxy is taken as the client.
    """
    client = scope.get("client")
    peer = client[0] if client else None
    if not peer:
        return Caller("unknown", "unknown")
    try:
        ipaddress.ip_address(peer)
    except ValueError:
        return Caller("unknown", "unknown")
    if trusted_proxies and ip_in_networks(peer, trusted_proxies):
        forwarded = Headers(scope=scope).get("x-forwarded-for", "")
        hops = [hop.strip() for hop in forwarded.split(",") if hop.strip()]
        for hop in reversed(hops):
            try:
                ipaddress.ip_address(hop)
            except ValueError:
                return Caller("unknown", "unknown")
            if not ip_in_networks(hop, trusted_proxies):
                return Caller(hop, "trusted_proxy_ip")
        return Caller(peer, "direct_ip")
    return Caller(peer, "direct_ip")


class RequestContextMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        access_log: bool = True,
        collector: DiagnosticsCollector | None = None,
        trusted_proxies: Iterable[str] = (),
    ) -> None:
        self.app = app
        self.access_log = access_log
        self.collector = collector
        self.trusted_proxies = parse_networks(trusted_proxies)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        incoming = headers.get("x-request-id", "")
        request_id = incoming if _SAFE_REQUEST_ID.match(incoming) else uuid4().hex
        caller = resolve_caller(scope, self.trusted_proxies)
        if caller.source == "trusted_proxy_ip":
            proto = headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
            if proto in ("http", "https"):
                scope["scheme"] = proto
        # State is shared with route handlers and with the outermost 500
        # handler (which runs outside this middleware).
        state = scope.setdefault("state", {})
        state["request_id"] = request_id
        state["caller"] = caller
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        status_code = 500
        detail: dict[str, object] = {}

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                response_headers = MutableHeaders(scope=message)
                if "x-request-id" not in response_headers:
                    response_headers.append("X-Request-ID", request_id)
                for header, key in _DETAIL_HEADERS.items():
                    value = response_headers.get(header)
                    if value is not None:
                        detail[key] = value
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except BaseException:
            # The outermost server-error handler has not run yet; record the
            # failure classification ourselves so it is never lost.
            status_code = 500
            state.setdefault("error_code", "internal_error")
            raise
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            method = str(scope.get("method", "-"))
            path = str(scope.get("path", "-"))
            if self.collector is not None and is_workload_path(path):
                error_code = state.get("error_code")
                if error_code:
                    detail["error"] = error_code
                self.collector.record(
                    method=method,
                    path=path,
                    status=status_code,
                    duration_ms=duration_ms,
                    caller=caller,
                    request_id=request_id,
                    detail=detail,
                )
            if self.access_log:
                extra = {
                    "method": method,
                    "path": path,
                    "status": status_code,
                    "duration_ms": duration_ms,
                    "client": caller.id,
                }
                if logger.isEnabledFor(logging.DEBUG):
                    extra["query"] = scope.get("query_string", b"").decode("latin-1")
                logger.info("request completed", extra=extra)
            request_id_var.reset(token)