"""Unit tests for app.db.database."""

from contextlib import asynccontextmanager
from unittest.mock import MagicMock, patch

import pytest

from sqlalchemy.pool import NullPool

from app.db.database import Base, build_engine_kwargs, get_db


@pytest.mark.anyio
async def test_get_db_yields_and_closes_session():
    fake_session = MagicMock()
    closed = False

    @asynccontextmanager
    async def _fake_session_cm():
        nonlocal closed
        try:
            yield fake_session
        finally:
            closed = True

    with patch("app.db.database.AsyncSessionLocal", return_value=_fake_session_cm()):
        gen = get_db()
        session = await gen.__anext__()
        assert session is fake_session
        assert closed is False

        with pytest.raises(StopAsyncIteration):
            await gen.__anext__()

    assert closed is True


def test_base_metadata_registers_all_tables():
    # Ensure model modules are imported so Base.metadata is populated
    import app.db.models  # noqa: F401

    expected = {
        "users",
        "user_auth",
        "oauth_accounts",
        "refresh_tokens",
        "password_reset_tokens",
        "chat_sessions",
        "chat_messages",
        "research_runs",
        "youtube_videos",
        "research_videos",
        "transcript_chunks",
        "resource_evaluations",
        "resource_rankings",
        "ranked_resources",
        "final_reports",
    }
    assert expected.issubset(set(Base.metadata.tables.keys()))


def test_build_engine_kwargs_dev_vs_prod_pooler():
    dev_kwargs = build_engine_kwargs("postgresql+asyncpg://postgres:postgres@localhost:5432/db", "dev")
    assert dev_kwargs["pool_pre_ping"] is True
    assert "poolclass" not in dev_kwargs
    assert dev_kwargs["connect_args"] == {}

    pooler_kwargs = build_engine_kwargs(
        "postgresql+asyncpg://postgres.ref:pw@aws-0-ap-south-1.pooler.supabase.com:6543/postgres",
        "prod",
    )
    assert pooler_kwargs["poolclass"] is NullPool
    assert "pool_pre_ping" not in pooler_kwargs
    assert pooler_kwargs["connect_args"] == {
        "statement_cache_size": 0,
        "prepared_statement_cache_size": 0,
    }

    prod_direct_kwargs = build_engine_kwargs("postgresql+asyncpg://u:p@db.host:5432/postgres", "prod")
    assert prod_direct_kwargs["poolclass"] is NullPool
    assert prod_direct_kwargs["connect_args"] == {}
