"""
Alembic Environment Configuration
==================================

WHY THIS EXISTS:
    Alembic needs to know:
    1. Where to find the database URL (from our Settings)
    2. What models to compare against (our SQLAlchemy Base.metadata)

    This file bridges Alembic's migration engine with our app's config.

HOW AUTOGENERATE WORKS:
    When you run `alembic revision --autogenerate -m "add users"`:
    1. Alembic connects to the database
    2. Inspects the actual tables
    3. Compares with Base.metadata (all our models)
    4. Generates a migration file with the differences

    For this to work, every model must be imported before Alembic runs.
    That's why we import all model modules below.
"""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config

from src.core.config import get_settings
from src.core.database import Base

# ── Import all models so Alembic can detect them ─────────
# Add imports here as you create new modules with models.
# Without these imports, autogenerate won't see the tables.
from src.modules.projects.models import Project, Workspace  # noqa: F401
from src.modules.auth.models import APIKey  # noqa: F401
from src.modules.model_registry.models import Model  # noqa: F401
from src.modules.routing.models import RoutingPolicy  # noqa: F401
from src.modules.usage.models import LLMRequestLog  # noqa: F401
from src.modules.prompts.models import PromptTemplate, PromptVersion  # noqa: F401


# Alembic Config object
config = context.config

# Setup logging from alembic.ini
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# This is the metadata that Alembic compares against the database
target_metadata = Base.metadata


def get_database_url() -> str:
    """Get database URL from our app settings."""
    return get_settings().database_url


def run_migrations_offline() -> None:
    """
    Run migrations in 'offline' mode.

    This generates SQL scripts without connecting to the database.
    Useful for reviewing migrations before applying them.
    """
    url = get_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection) -> None:
    """Run migrations with a live database connection."""
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """
    Run migrations in 'online' mode with async engine.

    WHY async:
        We use asyncpg (async PostgreSQL driver). Alembic needs
        to use the same async engine to connect. This function
        creates an async engine and runs migrations through it.
    """
    configuration = config.get_section(config.config_ini_section) or {}
    configuration["sqlalchemy.url"] = get_database_url()

    connectable = async_engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Entry point for online migrations — delegates to async."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
