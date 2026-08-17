"""
Test configuration for InboxOS backend.

IMPORTANT: Environment variables must be set before any app module is
imported, because app/config.py calls get_settings() at module level
and app/db/session.py creates the engine immediately on import.
The os.environ.setdefault calls below run at conftest import time,
which pytest guarantees happens before any test module is loaded.
"""

import os

# ---------------------------------------------------------------------------
# Test environment — must come before any `from app import ...`
# ---------------------------------------------------------------------------
# Valid Fernet keys: URL-safe base64-encoded 32 bytes (44 chars).
# Generated from: base64.urlsafe_b64encode(b"a" * 32)
os.environ.setdefault("OAUTH_TOKEN_ENCRYPTION_KEY", "YWFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWE=")
os.environ.setdefault("AI_SUMMARY_ENCRYPTION_KEY", "YmJiYmJiYmJiYmJiYmJiYmJiYmJiYmJiYmJiYmJiYmI=")
os.environ.setdefault("SNIPPET_ENCRYPTION_KEY", "Y2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2M=")
os.environ.setdefault("JWT_SECRET_KEY", "test-jwt-secret-key-not-for-production")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("DEBUG", "false")  # keep test output clean
# Fake OAuth credentials so the /auth/google endpoint doesn't 503 in tests.
# These are never sent to Google — tests mock the OAuth flow.
os.environ.setdefault("GOOGLE_CLIENT_ID", "test-client-id.apps.googleusercontent.com")
os.environ.setdefault("GOOGLE_CLIENT_SECRET", "test-client-secret")

# ---------------------------------------------------------------------------
# Now safe to import app modules
# ---------------------------------------------------------------------------
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.auth import models as _auth_models  # noqa: F401 — register ORM models before create_all
from app.db.base import Base
from app.db.session import get_db
from app.emails import models as _email_models  # noqa: F401 — register email + sync_jobs tables
from app.main import app
from app.rules import models as _rule_models  # noqa: F401 — register rules table

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(scope="session")
async def test_engine():
    """
    Single in-memory SQLite engine shared across the entire test session.
    StaticPool ensures all connections share the same underlying SQLite
    connection (required for in-memory DBs, which are per-connection).
    """
    engine = create_async_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
async def db_session(test_engine):
    """
    Provides a fresh database session per test, rolled back after each test
    so tests are fully isolated from each other.
    """
    session_factory = async_sessionmaker(
        test_engine,
        expire_on_commit=False,
        autoflush=False,
    )
    async with session_factory() as session:
        yield session
        await session.rollback()


@pytest.fixture
async def client(db_session: AsyncSession):
    """
    Async HTTP client pointed at the FastAPI app, with the DB dependency
    overridden to use the test session.
    """

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as ac:
        yield ac

    app.dependency_overrides.clear()
