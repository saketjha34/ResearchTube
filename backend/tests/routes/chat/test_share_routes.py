"""Unit tests for app.routes.chat.share_routes."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.limiter import limiter
from app.db.database import get_db
from app.main import app
from app.schema.chat import (
    ChatSessionResponse,
    ForkChatResponse,
    PublicSharedChatResponse,
    ShareChatResponse,
)
from app.services.auth.security_deps import get_current_user


@pytest.fixture
def share_client(mock_async_session):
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


def test_share_and_revoke_routes(share_client):
    client, _ = share_client
    sid = uuid4()
    now = datetime.now(timezone.utc)

    with patch(
        "app.routes.chat.share_routes.chat_service.create_or_get_share_link",
        new_callable=AsyncMock,
        return_value=ShareChatResponse(
            session_id=sid,
            share_token="tok123",
            share_url="/share/chat/tok123",
            is_shared=True,
            shared_at=now,
        ),
    ):
        resp_share = client.post(f"/chat/sessions/{sid}/share")
    assert resp_share.status_code == 200
    assert resp_share.json()["share_token"] == "tok123"

    with patch(
        "app.routes.chat.share_routes.chat_service.revoke_share_link",
        new_callable=AsyncMock,
        return_value=ChatSessionResponse(
            id=sid,
            title="Chat",
            scope_mode="none",
            video_id=None,
            research_run_id=None,
            is_archived=False,
            is_pinned=False,
            is_shared=False,
            share_token="tok123",
            shared_at=now,
            message_count=0,
            created_at=now,
            updated_at=now,
        ),
    ):
        resp_revoke = client.delete(f"/chat/sessions/{sid}/share")
    assert resp_revoke.status_code == 200
    assert resp_revoke.json()["is_shared"] is False


def test_public_shared_chat_and_fork_routes(share_client):
    client, _ = share_client
    now = datetime.now(timezone.utc)

    # Public endpoint works without get_current_user override
    app.dependency_overrides.pop(get_current_user, None)
    with patch(
        "app.routes.chat.share_routes.chat_service.get_public_shared_chat",
        new_callable=AsyncMock,
        return_value=PublicSharedChatResponse(
            id=uuid4(),
            title="Public Chat",
            share_token="tok123",
            created_at=now,
            shared_at=now,
            video_title="Video",
            youtube_video_id="yt1",
            messages=[],
        ),
    ):
        resp_pub = client.get("/chat/share/tok123")
    assert resp_pub.status_code == 200
    assert resp_pub.json()["title"] == "Public Chat"

    # Fork requires auth
    assert client.post("/chat/share/tok123/fork").status_code == 401

    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=uuid4())
    with patch(
        "app.routes.chat.share_routes.chat_service.fork_shared_chat",
        new_callable=AsyncMock,
        return_value=ForkChatResponse(
            new_session_id=uuid4(),
            title="Public Chat (Fork)",
            message_count=2,
            created_at=now,
        ),
    ):
        resp_fork = client.post("/chat/share/tok123/fork")
    assert resp_fork.status_code == 201
    assert resp_fork.json()["title"] == "Public Chat (Fork)"
