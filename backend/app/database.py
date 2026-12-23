"""Async SQLAlchemy engine, session factory and database bootstrap."""

import asyncio
import logging
from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from .config import get_settings

logger = logging.getLogger(__name__)

settings = get_settings()

engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_recycle=1800,
    pool_size=10,
    max_overflow=20,
)

SessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency that yields a request-scoped session."""
    async with SessionLocal() as session:
        yield session


async def init_db(
    retries: int | None = None,
    interval: float | None = None,
) -> None:
    """Wait for the database to become reachable, then create missing tables.

    This makes container startup resilient: the backend may start before MySQL
    finishes its first-time initialization.
    """
    from . import models  # noqa: F401  (register mappers on Base.metadata)

    attempts = retries if retries is not None else settings.db_connect_retries
    delay = interval if interval is not None else settings.db_connect_interval_seconds
    last_error: Exception | None = None

    for attempt in range(1, attempts + 1):
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            logger.info("Database is ready; tables verified.")
            return
        except Exception as exc:  # pragma: no cover - depends on external DB
            last_error = exc
            logger.warning(
                "Database not ready (attempt %s/%s): %s", attempt, attempts, exc
            )
            if attempt < attempts:
                await asyncio.sleep(delay)

    assert last_error is not None
    raise last_error
