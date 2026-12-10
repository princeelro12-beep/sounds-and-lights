"""SQLAlchemy engine, session factory and transaction helpers.

The application uses a fully synchronous data layer: SQLAlchemy sessions are
handed to FastAPI route handlers which run in the threadpool.  This keeps a
single source of truth for transaction semantics across SQLite, MySQL, and PostgreSQL.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import Engine, bindparam, create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import BASE_DIR, settings

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    """Declarative base for every ORM model."""


def _begin_immediate(dbapi_connection) -> None:  # pragma: no cover - driver hook
    """Open SQLite transactions with ``BEGIN IMMEDIATE``.

    SQLite's default is a *deferred* transaction, so two concurrent writers
    can both run a read-only availability check before either writes, and the
    loser only discovers the problem late with "database is locked".
    ``BEGIN IMMEDIATE`` takes the reserved write lock at transaction start,
    serialising writers so the availability re-check inside the transaction
    is guaranteed to observe committed state.

    In WAL mode readers are unaffected by the reserved lock, so concurrent
    read traffic is not penalised.  The driver is left at its default
    isolation level: the sqlite3 module only opens its own transaction while
    the connection is in autocommit mode, and ``BEGIN IMMEDIATE`` has
    already switched it out of that mode.
    """
    cursor = dbapi_connection.cursor()
    cursor.execute("BEGIN IMMEDIATE")
    cursor.close()


def _prepare_sqlite_path(url: str) -> None:
    """Ensure the directory holding the SQLite file exists."""
    parsed = make_url(url)
    if not parsed.database or parsed.database == ":memory:":
        return
    path = Path(parsed.database)
    if not path.is_absolute():
        path = BASE_DIR / path
    path.parent.mkdir(parents=True, exist_ok=True)


def _create_engine() -> Engine:
    url = settings.database_url
    
    if settings.is_sqlite:
        _prepare_sqlite_path(url)
        engine = create_engine(
            url,
            echo=settings.db_echo,
            future=True,
            connect_args={
                "check_same_thread": False,
                "timeout": settings.db_busy_timeout_ms / 1000,
            },
        )
        engine.dialect.do_begin = _begin_immediate  # type: ignore[method-assign]

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _record):  # pragma: no cover - driver hook
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute(f"PRAGMA busy_timeout={settings.db_busy_timeout_ms}")
            cursor.close()

        return engine

    if settings.is_mysql:
        # MySQL/MariaDB connection with connection pooling
        engine = create_engine(
            url,
            echo=settings.db_echo,
            future=True,
            pool_pre_ping=True,
            pool_recycle=3600,  # Recycle connections after 1 hour
            pool_size=10,
            max_overflow=20,
            connect_args={
                "charset": "utf8mb4",
                "autocommit": False,
            },
        )
        return engine

    # PostgreSQL and others
    return create_engine(
        url,
        echo=settings.db_echo,
        future=True,
        pool_pre_ping=True,
    )


engine = _create_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


def get_db() -> Iterator[Session]:
    """FastAPI dependency yielding a request-scoped session."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    """Standalone session for scripts, background jobs and seeding."""
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def lock_equipment(session: Session, equipment_ids: list[int]) -> None:
    """Serialise concurrent bookings that compete for the same equipment.

    On PostgreSQL and MySQL we take row-level locks in ascending id order, which gives a
    consistent lock ordering and therefore avoids deadlocks between competing
    transactions.  On SQLite the write lock is already held by the enclosing
    ``BEGIN IMMEDIATE`` transaction, so nothing extra is required.
    """
    if not equipment_ids or (not settings.is_postgres and not settings.is_mysql):
        return
    ordered = sorted(set(equipment_ids))
    statement = text("SELECT id FROM equipment WHERE id IN :ids ORDER BY id FOR UPDATE").bindparams(
        bindparam("ids", expanding=True)
    )
    session.execute(statement, {"ids": ordered})


def init_db() -> None:
    """Create tables for every registered model."""
    from app import models  # noqa: F401  (import registers the mappers)

    Base.metadata.create_all(bind=engine)
    logger.info("Database schema ready (%s)", settings.database_url)
