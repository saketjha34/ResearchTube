"""Unit tests for app.routes.youtube_research.history_routes."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.limiter import limiter
from app.db.database import get_db
from app.main import app
from app.schema.history import HistoryEntry, HistoryListResponse
from app.services.auth.security_deps import get_current_user


@pytest.fixture
def history_client(mock_async_session):
    prev_enabled = limiter.enabled
    limiter.enabled = False
    user = SimpleNamespace(id=uuid4())
    app.dependency_overrides[get_db] = lambda: mock_async_session
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        yield TestClient(app, raise_server_exceptions=False), user
    finally:
        app.dependency_overrides.clear()
        limiter.enabled = prev_enabled


def test_list_and_get_history_routes(history_client):
    client, user = history_client
    run_id = uuid4()
    entry = HistoryEntry(
        run_id=str(run_id),
        query="Async Python",
        status="completed",
        is_public=False,
        video_count=2,
        created_at=datetime.now(timezone.utc),
    )

    with patch(
        "app.routes.youtube_research.history_routes.youtube_research_service.get_user_history",
        new_callable=AsyncMock,
        return_value=HistoryListResponse(total=1, page=2, page_size=5, items=[entry]),
    ) as mock_list:
        resp = client.get("/youtube/history", params={"page": 2, "page_size": 5, "archived": True})
    assert resp.status_code == 200
    assert resp.json()["total"] == 1
    assert mock_list.await_args.kwargs["user_id"] == user.id
    assert mock_list.await_args.kwargs["archived"] is True

    assert client.get("/youtube/history", params={"page": 0}).status_code == 422

    with patch(
        "app.routes.youtube_research.history_routes.youtube_research_service.get_history_entry",
        new_callable=AsyncMock,
        return_value=entry,
    ):
        resp_one = client.get(f"/youtube/history/{run_id}")
    assert resp_one.status_code == 200
    assert resp_one.json()["query"] == "Async Python"

    assert client.get("/youtube/history/bad-uuid").status_code == 422

    app.dependency_overrides.pop(get_current_user, None)
    assert client.get("/youtube/history").status_code == 401


def test_delete_rename_share_pin_and_archive_history_routes(history_client):
    client, _ = history_client
    run_id = uuid4()

    with patch(
        "app.routes.youtube_research.history_routes.youtube_research_service.delete_history_entry",
        new_callable=AsyncMock,
        return_value={"success": True, "message": "Research run deleted successfully."},
    ):
        resp_del = client.delete(f"/youtube/history/{run_id}")
    assert resp_del.status_code == 200
    assert resp_del.json()["success"] is True

    with patch(
        "app.routes.youtube_research.history_routes.youtube_research_service.rename_history_entry",
        new_callable=AsyncMock,
        return_value={"success": True, "message": "Research run renamed successfully."},
    ) as mock_rename:
        resp_ren = client.patch(f"/youtube/history/{run_id}/rename", json={"query": "New Title"})
    assert resp_ren.status_code == 200
    assert mock_rename.await_args.kwargs["new_query"] == "New Title"
    assert client.post(f"/youtube/history/{run_id}/rename", json={"query": "X"}).status_code == 405

    with patch(
        "app.routes.youtube_research.history_routes.youtube_research_service.share_history_entry",
        new_callable=AsyncMock,
        return_value={"success": True, "is_public": True},
    ):
        assert client.patch(f"/youtube/history/{run_id}/share").json()["is_public"] is True

    with patch(
        "app.routes.youtube_research.history_routes.youtube_research_service.pin_history_entry",
        new_callable=AsyncMock,
        return_value={"run_id": str(run_id), "is_pinned": True},
    ):
        assert client.patch(f"/youtube/history/{run_id}/pin").json()["is_pinned"] is True

    with patch(
        "app.routes.youtube_research.history_routes.youtube_research_service.archive_history_entry",
        new_callable=AsyncMock,
        return_value={"run_id": str(run_id), "is_archived": True},
    ):
        assert client.patch(f"/youtube/history/{run_id}/archive").json()["is_archived"] is True
