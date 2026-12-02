"""Unit tests for app.routes.chat.message_routes."""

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
from app.schema.chat import ChatMessageResponse, SendMessageResponse
from app.services.auth.security_deps import get_current_user


@pytest.fixture
def msg_client(mock_async_session):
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


def test_send_message_route(msg_client):
    client, user = msg_client
    session_id = uuid4()
    now = datetime.now(timezone.utc)

    mock_resp = SendMessageResponse(
        user_message=ChatMessageResponse(
            id=uuid4(), session_id=session_id, role="user", content="Hi", created_at=now
        ),
        assistant_message=ChatMessageResponse(
            id=uuid4(), session_id=session_id, role="assistant", content="Hello!", created_at=now
        ),
    )

    with patch(
        "app.routes.chat.message_routes.chat_service.send_message",
        new_callable=AsyncMock,
        return_value=mock_resp,
    ) as mock_send:
        resp = client.post(f"/chat/sessions/{session_id}/messages", json={"message": "Hi"})
    assert resp.status_code == 200
    assert resp.json()["assistant_message"]["content"] == "Hello!"
    assert mock_send.await_args.kwargs["user_id"] == user.id

    assert client.post(f"/chat/sessions/{session_id}/messages", json={"message": ""}).status_code == 422
    assert client.get(f"/chat/sessions/{session_id}/messages").status_code == 405

    app.dependency_overrides.pop(get_current_user, None)
    assert client.post(f"/chat/sessions/{session_id}/messages", json={"message": "Hi"}).status_code == 401


@pytest.mark.anyio
async def test_stream_message_route_sse(mock_async_session):
    prev_enabled = limiter.enabled
    limiter.enabled = False
    user = SimpleNamespace(id=uuid4())
    session_id = uuid4()
    app.dependency_overrides[get_db] = lambda: mock_async_session
    app.dependency_overrides[get_current_user] = lambda: user

    async def _fake_stream(**_kwargs):
        yield 'event: user\ndata: {"role": "user"}\n\n'
        yield 'event: delta\ndata: {"text": "Hi"}\n\n'
        yield 'event: done\ndata: {"role": "assistant"}\n\n'

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            with patch(
                "app.routes.chat.message_routes.chat_service.stream_message",
                side_effect=_fake_stream,
            ):
                resp = await ac.post(
                    f"/chat/sessions/{session_id}/messages/stream",
                    json={"message": "Stream please"},
                )
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        assert "event: user" in resp.text
        assert "event: delta" in resp.text
        assert "event: done" in resp.text
    finally:
        app.dependency_overrides.clear()
        limiter.enabled = prev_enabled
