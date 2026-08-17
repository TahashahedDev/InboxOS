import asyncio
import os
from logging.config import fileConfig

from sqlalchemy.ext.asyncio import create_async_engine

from alembic import context
from app.auth import models as _auth_models  # noqa: F401 — registers auth tables

# ---------------------------------------------------------------------------
# Import all ORM models here so Alembic can detect schema changes.
# Add new model imports as each milestone introduces new tables.
# ---------------------------------------------------------------------------
from app.db.base import Base  # noqa: F401 — registers metadata
from app.emails import models as _email_models  # noqa: F401 — registers email + sync_jobs tables
from app.rules import models as _rule_models  # noqa: F401 — registers rules table

# ---------------------------------------------------------------------------
# Alembic config
# ---------------------------------------------------------------------------
config = context.config
target_metadata = Base.metadata

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Read the database URL from the environment — never hardcode it here.
DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+asyncpg://inboxos:inboxos@localhost:5432/inboxos",
)


def run_migrations_offline() -> None:
    """Generate SQL script without a live DB connection."""
    context.configure(
        url=DATABASE_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection) -> None:  # type: ignore[no-untyped-def]
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    engine = create_async_engine(DATABASE_URL)
    async with engine.begin() as conn:
        await conn.run_sync(do_run_migrations)
    await engine.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
