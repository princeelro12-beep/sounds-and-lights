"""Force Dynamic Pro — FastAPI application factory."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes import availability, bookings, catalog, chat, pages
from app.api.routes.admin.index import router as admin_index_router
from app.api.routes.admin.messages import router as admin_messages_router
from app.api.routes.customer.auth import router as customer_auth_router
from app.api.routes.customer.bookings import router as customer_bookings_router
from app.api.routes.customer.messages import router as customer_messages_router
from app.api.routes.customer.profile import router as customer_profile_router
from app.core.config import BASE_DIR, settings
from app.core.database import init_db, session_scope
from app.core.errors import DomainError
from app.core.logging_config import configure_logging
from app.core.middleware import access_logging, normalize_path, security_headers
from app.seed.seed_data import seed_database
from app.services.booking_service import expire_pending_bookings

configure_logging()
logger = logging.getLogger("app")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    with session_scope() as session:
        summary = seed_database(session)
        expired = expire_pending_bookings(session)
    logger.info("Seed complete: %s (expired %s pending bookings)", summary, expired)
    yield


app = FastAPI(
    title=settings.app_name,
    description=settings.app_description,
    version="1.1.0",
    debug=settings.debug,
    lifespan=lifespan,
)

app.middleware("http")(access_logging)
app.middleware("http")(normalize_path)
app.middleware("http")(security_headers)


# ------------------------------------------------------------------- errors
def _wants_html(request: Request) -> bool:
    path = request.url.path
    if path.startswith(("/api/", "/static/")):
        return False
    return "text/html" in (request.headers.get("accept") or "")


def _error_page(request: Request, status_code: int, title: str, message: str):
    from app.web import render

    return render(
        request,
        "error.html",
        {"status_code": status_code, "title": title, "message": message},
        status_code=status_code,
    )


def _error_json(status_code: int, code: str, message: str, details: dict | None = None):
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message, "details": details or {}}},
    )


@app.exception_handler(DomainError)
async def domain_error_handler(request: Request, exc: DomainError):
    if _wants_html(request) and exc.status_code == 404:
        return _error_page(request, 404, "We couldn't find that", exc.message)
    return JSONResponse(status_code=exc.status_code, content=exc.to_payload())


_FIELD_LABELS = {"customer_email": "email", "customer_name": "name", "customer_phone": "phone"}


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_request: Request, exc: RequestValidationError):
    """Turn pydantic errors into one friendly sentence plus per-field messages."""
    fields: dict[str, str] = {}
    for err in exc.errors():
        loc = [str(p) for p in err.get("loc", []) if p not in ("body", "query", "path")]
        field = loc[-1] if loc else "request"
        msg = err.get("msg", "Invalid value").removeprefix("Value error, ")
        fields.setdefault(field, msg)
    if fields:
        field, msg = next(iter(fields.items()))
        label = _FIELD_LABELS.get(field, field.replace("_", " "))
        message = msg if field in ("request", "__root__") else f"Please check your {label}: {msg[0].lower()}{msg[1:]}"
    else:
        message = "Some of the information you entered isn't valid."
    return _error_json(422, "validation_error", message, {"fields": fields})


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    if _wants_html(request):
        if exc.status_code == 404:
            message = "The page you're looking for doesn't exist or has moved."
            return _error_page(request, 404, "Page not found", message)
        if exc.status_code == 401:
            from starlette.responses import RedirectResponse

            login = "/admin/login" if request.url.path.startswith("/admin") else "/customer/login"
            return RedirectResponse(url=f"{login}?next={request.url.path}", status_code=302)
    code = {401: "unauthorized", 403: "forbidden", 404: "not_found"}.get(exc.status_code, "http_error")
    return _error_json(exc.status_code, code, str(exc.detail))


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("unhandled exception on %s %s", request.method, request.url.path)
    if _wants_html(request):
        return _error_page(
            request,
            500,
            "Something went wrong",
            f"An unexpected error occurred. Please try again, or contact us at {settings.contact_phone}.",
        )
    return _error_json(500, "internal_error", "Something went wrong on our side. Please try again.")


@app.get("/api/health", tags=["health"])
def health():
    return {"status": "ok", "app": settings.app_name, "database": settings.database_label}


# ------------------------------------------------------------------- static
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

# ------------------------------------------------------------------- public
app.include_router(catalog.router)
app.include_router(availability.router)
app.include_router(bookings.router)
app.include_router(chat.router)
app.include_router(customer_auth_router)
app.include_router(customer_profile_router)
app.include_router(customer_bookings_router)
app.include_router(customer_messages_router)
app.include_router(pages.router)

# ------------------------------------------------------------------- admin
app.include_router(admin_index_router)
app.include_router(admin_messages_router)


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    for name, media in (("favicon.ico", "image/x-icon"), ("favicon.svg", "image/svg+xml")):
        path = BASE_DIR / "static" / name
        if path.exists():
            return FileResponse(path, media_type=media)
    return Response(status_code=204)


@app.get("/{path:path}", include_in_schema=False)
def catch_all(path: str):
    raise StarletteHTTPException(status_code=404, detail=f"Not found: /{path}")
