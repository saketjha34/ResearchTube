"""Unit tests for app.routes.youtube_research.research_routes."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient

from app.core.limiter import limiter
from app.db.database import get_db
from app.main import app
from app.schema.history import HistoryEntry
from app.schema.youtube import FinalReport, ResearchAPIResponse
from app.services.auth.security_deps import get_current_user


@pytest.mark.anyio
async def test_post_research_route_and_auth(
    mock_async_session, sample_research_result, sample_resource_analysis
):
    prev_enabled = limiter.enabled
    limiter.enabled = False
    user = SimpleNamespace(id=uuid4())
    app.dependency_overrides[get_db] = lambda: mock_async_session
    app.dependency_overrides[get_current_user] = lambda: user

    mock_resp = ResearchAPIResponse(
        success=True,
        report=FinalReport(
            research_question="How to learn FastAPI?",
            executive_summary="Summary",
            methodology="Semantic search",
            conclusion="Start with video 1.",
        ),
        research_result=sample_research_result,
        analysis=sample_resource_analysis,
    )

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            with patch(
                "app.routes.youtube_research.research_routes.youtube_research_service.run_pipeline",
                new_callable=AsyncMock,
                return_value=mock_resp,
            ) as mock_run:
                resp = await ac.post(
                    "/youtube/research",
                    json={"query": "Learn FastAPI", "video_count": 2},
                )
            assert resp.status_code == 200
            assert resp.json()["success"] is True
            assert resp.json()["report"]["research_question"] == "How to learn FastAPI?"
            assert mock_run.await_args.kwargs["current_user"] is user

            assert (await ac.post("/youtube/research", json={})).status_code == 422
            assert (await ac.get("/youtube/research")).status_code == 405

            app.dependency_overrides.pop(get_current_user, None)
            assert (
                await ac.post("/youtube/research", json={"query": "Learn FastAPI"})
            ).status_code == 401
    finally:
        app.dependency_overrides.clear()
        limiter.enabled = prev_enabled


def test_get_shared_history_entry_public_route(mock_async_session):
    prev_enabled = limiter.enabled
    limiter.enabled = False
    app.dependency_overrides[get_db] = lambda: mock_async_session
    run_id = uuid4()
    now = datetime.now(timezone.utc)

    entry = HistoryEntry(
        run_id=str(run_id),
        query="Public query",
        status="completed",
        is_public=True,
        video_count=1,
        created_at=now,
    )

    try:
        client = TestClient(app, raise_server_exceptions=False)
        with patch(
            "app.routes.youtube_research.research_routes.youtube_research_service.get_shared_history_entry",
            new_callable=AsyncMock,
            return_value=entry,
        ):
            resp = client.get(f"/youtube/shared/{run_id}")
        assert resp.status_code == 200
        assert resp.json()["run_id"] == str(run_id)
        assert resp.json()["is_public"] is True

        assert client.get("/youtube/shared/not-a-uuid").status_code == 422
    finally:
        app.dependency_overrides.clear()
        limiter.enabled = prev_enabled
