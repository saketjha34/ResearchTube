"""Unit tests for app.routes.user."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient

from app.core.limiter import limiter
from app.db.database import get_db
from app.main import app
from app.schema.user_stats import UserStatsResponse
from app.services.auth.security_deps import get_current_user


def _empty_stats() -> UserStatsResponse:
    return UserStatsResponse(
        total_research_runs=2,
        completed_research_runs=2,
        failed_research_runs=0,
        total_videos_analyzed=4,
        total_views_analyzed=1000,
        average_videos_per_run=2.0,
        total_channels_discovered=2,
        average_run_duration_seconds=12.5,
        average_relevance_score=9.0,
        average_educational_score=8.5,
        average_coverage_score=8.0,
        total_beginner_friendly_videos=3,
        total_transcript_chunks=40,
        top_channels=[],
        top_concepts=[],
    )


def test_get_user_stats_route(mock_async_session):
    prev_enabled = limiter.enabled
    limiter.enabled = False
    user = SimpleNamespace(id=uuid4())
    app.dependency_overrides[get_db] = lambda: mock_async_session
    app.dependency_overrides[get_current_user] = lambda: user

    try:
        client = TestClient(app, raise_server_exceptions=False)
        with patch(
            "app.routes.user.user_service.get_user_stats",
            new_callable=AsyncMock,
            return_value=_empty_stats(),
        ) as mock_stats:
            resp = client.get("/user/stats")
        assert resp.status_code == 200
        assert resp.json()["total_research_runs"] == 2
        mock_stats.assert_awaited_once_with(mock_async_session, user.id)

        assert client.post("/user/stats").status_code == 405

        app.dependency_overrides.pop(get_current_user, None)
        assert client.get("/user/stats").status_code == 401
    finally:
        app.dependency_overrides.clear()
        limiter.enabled = prev_enabled


@pytest.mark.anyio
async def test_delete_user_account_route(mock_async_session):
    prev_enabled = limiter.enabled
    limiter.enabled = False
    user = SimpleNamespace(id=uuid4())
    mock_async_session.delete = AsyncMock()
    app.dependency_overrides[get_db] = lambda: mock_async_session
    app.dependency_overrides[get_current_user] = lambda: user

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            resp = await ac.delete("/user/account")
            assert resp.status_code == 204
            mock_async_session.delete.assert_awaited_once_with(user)
            mock_async_session.commit.assert_awaited_once()

            assert (await ac.get("/user/account")).status_code == 405

            app.dependency_overrides.pop(get_current_user, None)
            assert (await ac.delete("/user/account")).status_code == 401
    finally:
        app.dependency_overrides.clear()
        limiter.enabled = prev_enabled
