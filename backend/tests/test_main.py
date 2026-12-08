"""Unit tests for app.main (health, root, middleware, lifespan, and rate-limit handler)."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from slowapi.errors import RateLimitExceeded

from app.main import SelectiveGZipMiddleware, app, lifespan


def test_root_health_and_cors_headers():
    client = TestClient(app)

    root_resp = client.get("/", headers={"Origin": "http://localhost:5173"})
    assert root_resp.status_code == 200
    assert root_resp.json() == {"message": "YouTube Research API is running"}
    assert root_resp.headers.get("access-control-allow-origin") == "http://localhost:5173"

    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json() == {"status": "healthy"}


@pytest.mark.anyio
async def test_selective_gzip_middleware_skips_stream_paths():
    inner_app = AsyncMock()
    middleware = SelectiveGZipMiddleware(inner_app, minimum_size=1000)
    middleware.gzip_app = AsyncMock()

    receive = AsyncMock()
    send = AsyncMock()

    await middleware({"type": "http", "path": "/chat/sessions/1/messages/stream"}, receive, send)
    inner_app.assert_awaited_once()
    middleware.gzip_app.assert_not_awaited()

    inner_app.reset_mock()
    await middleware({"type": "http", "path": "/youtube/history"}, receive, send)
    middleware.gzip_app.assert_awaited_once()
    inner_app.assert_not_awaited()


@pytest.mark.anyio
async def test_lifespan_and_rate_limit_handler():
    assert RateLimitExceeded in app.exception_handlers

    mock_engine = MagicMock()
    mock_engine.dispose = AsyncMock()
    with (
        patch("app.main.configure_logging") as mock_cfg,
        patch("app.main.init_db", new_callable=AsyncMock) as mock_init_db,
        patch("app.main.engine", mock_engine),
        patch("app.main.settings.ENVIRONMENT", "dev"),
    ):
        async with lifespan(app):
            pass

    mock_cfg.assert_called_once()
    mock_init_db.assert_awaited_once()
    mock_engine.dispose.assert_awaited_once()


@pytest.mark.anyio
async def test_lifespan_skips_init_db_in_prod():
    mock_engine = MagicMock()
    mock_engine.dispose = AsyncMock()
    with (
        patch("app.main.configure_logging") as mock_cfg,
        patch("app.main.init_db", new_callable=AsyncMock) as mock_init_db,
        patch("app.main.engine", mock_engine),
        patch("app.main.settings.ENVIRONMENT", "prod"),
    ):
        async with lifespan(app):
            pass

    mock_cfg.assert_called_once()
    mock_init_db.assert_not_awaited()
    mock_engine.dispose.assert_awaited_once()
