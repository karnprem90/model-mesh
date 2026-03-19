"""
ModelMesh Database Module
=========================

WHY THIS EXISTS:
    Centralizes all database connection management:
    - Engine creation (connection pool to PostgreSQL)
    - Session factory (how we create database sessions)
    - Base model class (shared columns for all tables)
    - Session dependency (how FastAPI routes get a DB session)

WHY async (asyncpg):
    LLM gateway requests are I/O-bound (waiting on provider HTTP calls).
    Async SQLAlchemy lets us handle thousands of concurrent requests without
    blocking threads. Each request gets a lightweight coroutine, not a thread.

    Alternative: sync psycopg2 + thread pool — works, but wastes memory
    at high concurrency (each thread = ~8MB stack).

PATTERN:
    Unit of Work — each request gets one session. All operations within
    that request share the same session and commit/rollback together.
    FastAPI's dependency injection + async context manager makes this clean.
"""

from datetime import datetime
from typing import AsyncGenerator
from uuid import UUID, uuid4
from sqlalchemy import MetaData, func
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from src.core.config import get_settings

# ── Naming Convention ────────────────────────────────────────────
# Explicit naming convention for constraints/indexes.
# Without this, Alembic auto-generates ugly names like "ix_some_random_hash".
# With this, you get predictable names like "ix_api_key_project_id".

NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

metadata = MetaData(naming_convention=NAMING_CONVENTION)


# ── Base Model ───────────────────────────────────────────────────


class Base(DeclarativeBase):
    """
    Base class for all SQLAlchemy models.

    Provides:
    - Consistent metadata with naming conventions
    - Common id/created_at/updated_at columns via TimestampMixin

    WHY a custom Base instead of just DeclarativeBase:
        We attach our naming convention to the metadata, and we'll add
        shared behavior (repr, to_dict) here as the project grows.
    """

    metadata = metadata


class TimestampMixin:
    """
    Mixin that adds id, created_at, and updated_at to any model.

    WHY a mixin and not on Base:
        Some tables (like association tables) don't need timestamps.
        Mixins let you opt-in per model.

    WHY uuid4 (for now):
        UUIDs are globally unique, which is essential for distributed systems.
        We're using uuid4 (random) for now. uuid7 (time-ordered) would be better
        for B-tree index performance, but the package has import issues.
        We can switch to uuid7 later without any migration — the column type
        is the same (UUID), only the generation strategy changes.
    """

    id: Mapped[UUID] = mapped_column(
        primary_key=True, default=uuid4, sort_order=-10
    )
    created_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), sort_order=100
    )
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now(), sort_order=101
    )


# ── Engine & Session ─────────────────────────────────────────────


def create_engine():
    """
    Create the async SQLAlchemy engine.

    Engine = connection pool. It manages a pool of database connections
    that are reused across requests (creating a new TCP connection per
    request would be too slow).

    pool_size=20: Up to 20 persistent connections.
    max_overflow=10: Allow 10 additional connections under load (then reject).
    pool_recycle=3600: Recycle connections after 1 hour (prevents stale connections).
    echo: Log all SQL in debug mode (very useful for development).
    """
    settings = get_settings()
    return create_async_engine(
        settings.database_url,
        echo=settings.debug,
        pool_size=20,
        max_overflow=10,
        pool_recycle=3600,
        pool_pre_ping=True,  # Test connection health before using it
    )


engine = create_engine()

# Session factory — creates new AsyncSession instances
# expire_on_commit=False: After commit, objects stay usable without re-querying
async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency that provides a database session per request.

    Usage in routes:
        @router.get("/projects")
        async def list_projects(db: AsyncSession = Depends(get_db_session)):
            ...

    The session auto-closes when the request finishes.
    If an exception occurs, the session rolls back automatically.

    WHY yield (not return):
        yield makes this an async generator — FastAPI runs cleanup
        code (session.close()) after the route handler finishes.
        This is the "Unit of Work" pattern: one session per request,
        auto-cleanup on exit.
    """
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
