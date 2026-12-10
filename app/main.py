"""Force Dynamic Pro — FastAPI application factory."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes import availability, bookings, catalog, chat, pages
from app.api.routes.admin.index import router as admin_index_router
from app.api.routes.customer.auth import router as customer_auth_router
from app.api.routes.customer.bookings import router as customer_bookings_router
from app.api.routes.customer.profile import router as customer_profile_router
from app.core.config import settings
from app.core.database import init_db, session_scope
from app.core.errors import DomainError
from app.core.logging_config import configure_logging
from app.core.middleware import access_logging, normalize_path
from app.seed.seed_data import seed_database
from app.services.booking_service import expire_pending_bookings

configure_logging()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    with session_scope() as session:
        summary = seed_database(session)
        expired = expire_pending_bookings(session)
    # log seed summary quietly
    import logging

    logging.getLogger("app").info("Seed complete: %s (expired %s pending bookings)", summary, expired)
    yield


app = FastAPI(
    title=settings.app_name,
    description=settings.app_description,
    version="1.0.0",
    debug=settings.debug,
    lifespan=lifespan,
)

app.middleware("http")(access_logging)
app.middleware("http")(normalize_path)


@app.exception_handler(DomainError)
async def domain_error_handler(_request: Request, exc: DomainError):
    return JSONResponse(status_code=exc.status_code, content=exc.to_payload())


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(_request: Request, exc: StarletteHTTPException):
    code = "not_found" if exc.status_code == 404 else "http_error"
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": code, "message": exc.detail, "details": {}}},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception):
    logging.getLogger("app").exception("unhandled exception")
    return JSONResponse(
        status_code=500,
        content={"error": {"code": "internal_error", "message": "Internal server error", "details": {}}},
    )


@app.get("/api/health", tags=["health"])
def health():
    return {"status": "ok", "app": settings.app_name, "database": "sqlite" if settings.is_sqlite else "postgres"}


# ------------------------------------------------------------------- static
app.mount("/static", StaticFiles(directory="static"), name="static")

# ------------------------------------------------------------------- public
app.include_router(catalog.router)
app.include_router(availability.router)
app.include_router(bookings.router)
app.include_router(chat.router)
app.include_router(customer_auth_router)
app.include_router(customer_profile_router)
app.include_router(customer_bookings_router)
app.include_router(pages.router)

# ------------------------------------------------------------------- admin
app.include_router(admin_index_router)

# expose templates for any module that needs them
templates = Jinja2Templates(directory="app/templates")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    from pathlib import Path

    path = Path("static/favicon.ico")
    if path.exists():
        return FileResponse(path, media_type="image/x-icon")
    from fastapi import Response

    return Response(status_code=204)


@app.get("/{path:path}", include_in_schema=False)
def catch_all(path: str):
    from app.core.errors import NotFoundError

    raise NotFoundError(f"Not found: /{path}")
