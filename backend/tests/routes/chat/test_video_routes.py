"""Unit tests for app.routes.chat.video_routes."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.limiter import limiter
from app.db.database import get_db
from app.main import app
from app.schema.chat import AvailableVideosResponse, ChatGreetingResponse
from app.services.auth.security_deps import get_current_user, get_optional_user


@pytest.fixture
def video_client(mock_async_session):
    prev_enabled = limiter.enabled
    limiter.enabled = False
    user = SimpleNamespace(id=uuid4(), full_name="Saket Kumar", email="s@example.com")
    app.dependency_overrides[get_db] = lambda: mock_async_session
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_optional_user] = lambda: user
    try:
        yield TestClient(app, raise_server_exceptions=False), user
    finally:
        app.dependency_overrides.clear()
        limiter.enabled = prev_enabled


def test_get_chat_greeting_route(video_client):
    client, _ = video_client

    with patch(
        "app.routes.chat.video_routes.chat_service.get_chat_greeting",
        return_value=ChatGreetingResponse(
            greeting="Hey Alex, what are we researching today?",
            user_name="Alex",
            sentences=["Hey Alex, what are we researching today?"],
        ),
    ) as mock_greet:
        resp = client.get("/chat/greeting", params={"name": "Alex"})
    assert resp.status_code == 200
    assert resp.json()["user_name"] == "Alex"
    assert mock_greet.call_args.kwargs["name_override"] == "Alex"


def test_list_available_videos_route(video_client):
    client, _ = video_client

    with patch(
        "app.routes.chat.video_routes.chat_service.list_available_videos",
        new_callable=AsyncMock,
        return_value=AvailableVideosResponse(videos=[], total=0),
    ):
        resp = client.get("/chat/available-videos")
    assert resp.status_code == 200
    assert resp.json() == {"videos": [], "total": 0}

    assert client.post("/chat/available-videos").status_code == 405

    app.dependency_overrides.pop(get_current_user, None)
    assert client.get("/chat/available-videos").status_code == 401
