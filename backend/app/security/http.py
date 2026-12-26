"""Security headers, request ids, request size limits and access logging (pure ASGI middleware)."""

import json
import logging
import time
import uuid
from typing import Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

log = logging.getLogger("livequote.http")

API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
# PDFs are shown inline in an iframe on the same site, so they may be framed by the same origin.
PDF_CSP = "default-src 'none'; frame-ancestors 'self'; base-uri 'none'"
MULTIPART = b"multipart/form-data"


class SecurityMiddleware:
    def __init__(self, app: ASGIApp, *, max_json: int, max_upload: int, hsts: bool) -> None:
        self.app, self.max_json, self.max_upload, self.hsts = app, max_json, max_upload, hsts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers") or [])
        rid = headers.get(b"x-request-id", b"").decode()[:64] or uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = rid
        is_multipart = headers.get(b"content-type", b"").startswith(MULTIPART)
        limit = self.max_upload if is_multipart else self.max_json
        declared = headers.get(b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > limit:
            await _reject(send, 413, "The request is too large.", rid)
            return
        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise _TooLargeError
            return message

        path: str = scope.get("path", "")
        start = time.perf_counter()
        status = 500

        async def send_with_headers(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                h: list[tuple[bytes, bytes]] = list(message.get("headers", []))
                ctype = dict(h).get(b"content-type", b"")
                csp = PDF_CSP if ctype.startswith(b"application/pdf") else API_CSP
                h += [
                    (b"x-request-id", rid.encode()),
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"x-frame-options", b"SAMEORIGIN"),
                    (b"cross-origin-opener-policy", b"same-origin"),
                    (b"permissions-policy", b"camera=(), geolocation=(), microphone=(self)"),
                    (b"content-security-policy", csp.encode()),
                ]
                if path.startswith("/public/"):
                    h += [(b"x-robots-tag", b"noindex, nofollow"), (b"cache-control", b"no-store")]
                if self.hsts:
                    h.append((b"strict-transport-security", b"max-age=31536000; includeSubDomains"))
                message["headers"] = h
            await send(message)

        try:
            await self.app(scope, limited_receive, send_with_headers)
        except _TooLargeError:
            await _reject(send, 413, "The request is too large.", rid)
            status = 413
        finally:
            log.info(
                "request",
                extra={
                    "request_id": rid,
                    "method": scope.get("method"),
                    "path": _redact_path(path),
                    "status": status,
                    "ms": round((time.perf_counter() - start) * 1000, 1),
                },
            )


class _TooLargeError(Exception):
    pass


def _redact_path(path: str) -> str:
    """Customer tokens are secrets: never write them to logs."""
    parts = path.split("/")
    if len(parts) > 3 and parts[1] == "public":
        parts[3] = "***"
    return "/".join(parts)


async def _reject(send: Send, status: int, detail: str, rid: str) -> None:
    body = json.dumps({"detail": detail}).encode()
    headers: list[Any] = [
        (b"content-type", b"application/json"),
        (b"content-length", str(len(body)).encode()),
        (b"x-request-id", rid.encode()),
    ]
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})
