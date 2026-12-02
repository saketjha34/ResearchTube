"""Unit tests for app.routes.chat.session_routes."""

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
    ChatSessionDetailResponse,
    ChatSessionListResponse,
    ChatSessionResponse,
)
from app.services.auth.security_deps import get_current_user


def _session_resp(session_id=None, title="My Chat", **overrides):
    now = datetime.now(timezone.utc)
    data = {
        "id": session_id or uuid4(),
        "title": title,
        "scope_mode": "none",
        "video_id": None,
        "research_run_id": None,
        "is_archived": False,
        "is_pinned": False,
        "is_shared": False,
        "share_token": None,
        "shared_at": None,
        "message_count": 0,
        "created_at": now,
        "updated_at": now,
    }
    data.update(overrides)
    return ChatSessionResponse(**data)


@pytest.fixture
def session_client(mock_async_session):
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


def test_create_list_get_and_delete_chat_sessions(session_client):
    client, user = session_client
    sess = _session_resp()

    with patch(
        "app.routes.chat.session_routes.chat_service.create_session",
        new_callable=AsyncMock,
        return_value=sess,
    ):
        resp_create = client.post("/chat/sessions", json={"title": "My Chat"})
    assert resp_create.status_code == 201
    assert resp_create.json()["title"] == "My Chat"

    with patch(
        "app.routes.chat.session_routes.chat_service.list_sessions",
        new_callable=AsyncMock,
        return_value=ChatSessionListResponse(sessions=[sess], total=1),
    ) as mock_list:
        resp_list = client.get("/chat/sessions", params={"include_archived": True, "archived_only": False})
    assert resp_list.status_code == 200
    assert resp_list.json()["total"] == 1
    assert mock_list.await_args.kwargs["include_archived"] is True

    detail = ChatSessionDetailResponse(**sess.model_dump(), messages=[])
    with patch(
        "app.routes.chat.session_routes.chat_service.get_session",
        new_callable=AsyncMock,
        return_value=detail,
    ):
        resp_get = client.get(f"/chat/sessions/{sess.id}")
    assert resp_get.status_code == 200
    assert resp_get.json()["messages"] == []

    assert client.get("/chat/sessions/not-a-uuid").status_code == 422

    with patch(
        "app.routes.chat.session_routes.chat_service.delete_session",
        new_callable=AsyncMock,
    ) as mock_del:
        resp_del = client.delete(f"/chat/sessions/{sess.id}")
    assert resp_del.status_code == 204
    assert mock_del.await_args.kwargs["user_id"] == user.id


def test_archive_rename_scope_and_pin_chat_sessions(session_client):
    client, _ = session_client
    sid = uuid4()

    with patch(
        "app.routes.chat.session_routes.chat_service.archive_session",
        new_callable=AsyncMock,
        return_value=_session_resp(session_id=sid, is_archived=True),
    ):
        resp_arch = client.patch(f"/chat/sessions/{sid}/archive")
    assert resp_arch.status_code == 200
    assert resp_arch.json()["is_archived"] is True

    with patch(
        "app.routes.chat.session_routes.chat_service.rename_session",
        new_callable=AsyncMock,
        return_value=_session_resp(session_id=sid, title="Renamed"),
    ):
        resp_ren = client.patch(f"/chat/sessions/{sid}/rename", json={"title": "Renamed"})
    assert resp_ren.status_code == 200
    assert resp_ren.json()["title"] == "Renamed"
    assert client.post(f"/chat/sessions/{sid}/rename", json={"title": "X"}).status_code == 405

    with patch(
        "app.routes.chat.session_routes.chat_service.update_session_scope",
        new_callable=AsyncMock,
        return_value=_session_resp(session_id=sid, scope_mode="all"),
    ):
        resp_scope = client.patch(f"/chat/sessions/{sid}/scope", json={"scope_mode": "all"})
    assert resp_scope.status_code == 200
    assert resp_scope.json()["scope_mode"] == "all"

    with patch(
        "app.routes.chat.session_routes.chat_service.toggle_pin_session",
        new_callable=AsyncMock,
        return_value=_session_resp(session_id=sid, is_pinned=True),
    ):
        resp_pin = client.patch(f"/chat/sessions/{sid}/pin")
    assert resp_pin.status_code == 200
    assert resp_pin.json()["is_pinned"] is True

    app.dependency_overrides.pop(get_current_user, None)
    assert client.get("/chat/sessions").status_code == 401
