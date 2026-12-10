"""HTTP middleware: access logging, URL normalisation and security headers."""

from __future__ import annotations

import logging
import time
import uuid

from fastapi import Request
from starlette.responses import RedirectResponse

logger = logging.getLogger("app.access")


async def access_logging(request: Request, call_next):
    request_id = str(uuid.uuid4())
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = (time.perf_counter() - start) * 1000
    logger.info(
        "request handled",
        extra={
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "duration_ms": round(duration_ms, 2),
            "client": request.client.host if request.client else None,
        },
    )
    response.headers["X-Request-Id"] = request_id
    return response


async def normalize_path(request: Request, call_next):
    """Redirect ``/page/`` to ``/page`` for HTML routes (API and static are left alone)."""
    path = request.url.path
    if (
        request.method in ("GET", "HEAD")
        and len(path) > 1
        and path.endswith("/")
        and not path.startswith(("/static", "/api/"))
    ):
        target = path.rstrip("/") or "/"
        if request.url.query:
            target += "?" + request.url.query
        return RedirectResponse(url=target, status_code=307)
    return await call_next(request)


async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response
