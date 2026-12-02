"""Unit tests for app.core.init_db."""

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.init_db import ensure_database_exists, init_db


@pytest.mark.anyio
async def test_ensure_database_exists_creates_missing_db():
    mock_conn = MagicMock()
    scalar_res = MagicMock()
    scalar_res.scalar.return_value = None
    mock_conn.execute = AsyncMock(side_effect=[scalar_res, None])

    @asynccontextmanager
    async def _connect():
        yield mock_conn

    mock_temp_engine = MagicMock()
    mock_temp_engine.connect = _connect
    mock_temp_engine.dispose = AsyncMock()

    with patch("app.core.init_db.create_async_engine", return_value=mock_temp_engine):
        await ensure_database_exists()

    assert mock_conn.execute.await_count == 2
    mock_temp_engine.dispose.assert_awaited_once()


@pytest.mark.anyio
async def test_init_db_enables_pgvector_and_creates_tables():
    mock_conn = MagicMock()
    mock_conn.execute = AsyncMock()
    mock_conn.run_sync = AsyncMock()

    @asynccontextmanager
    async def _begin():
        yield mock_conn

    mock_engine = MagicMock()
    mock_engine.begin = _begin

    with (
        patch("app.core.init_db.ensure_database_exists", new_callable=AsyncMock) as mock_ensure,
        patch("app.core.init_db.engine", mock_engine),
    ):
        await init_db()

    mock_ensure.assert_awaited_once()
    mock_conn.execute.assert_awaited_once()
    mock_conn.run_sync.assert_awaited_once()
