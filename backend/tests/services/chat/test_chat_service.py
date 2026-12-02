"""Unit tests for app.services.chat.chat_service facade."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from app.schema.chat import CreateChatSessionRequest, SendMessageRequest, UpdateSessionScopeRequest
from app.services.chat.chat_service import ChatService


@pytest.mark.anyio
async def test_chat_service_delegates_to_domain_services(mock_async_session):
    svc = ChatService()
    user_id = uuid4()
    session_id = uuid4()

    svc.greetings = MagicMock()
    svc.greetings.list_available_videos = AsyncMock(return_value="videos")
    svc.greetings.get_chat_greeting = MagicMock(return_value="greeting")

    svc.sessions = MagicMock()
    svc.sessions.create_session = AsyncMock(return_value="created")
    svc.sessions.list_sessions = AsyncMock(return_value="listed")
    svc.sessions.get_session = AsyncMock(return_value="detail")
    svc.sessions.delete_session = AsyncMock(return_value=None)
    svc.sessions.archive_session = AsyncMock(return_value="archived")
    svc.sessions.toggle_pin_session = AsyncMock(return_value="pinned")
    svc.sessions.rename_session = AsyncMock(return_value="renamed")
    svc.sessions.update_session_scope = AsyncMock(return_value="scoped")

    svc.sharing = MagicMock()
    svc.sharing.create_or_get_share_link = AsyncMock(return_value="shared")
    svc.sharing.revoke_share_link = AsyncMock(return_value="revoked")
    svc.sharing.get_public_shared_chat = AsyncMock(return_value="public")
    svc.sharing.fork_shared_chat = AsyncMock(return_value="forked")
    svc.sharing.find_shared_session = AsyncMock(return_value="found")

    svc.messaging = MagicMock()
    svc.messaging.send_message = AsyncMock(return_value="sent")

    async def _fake_stream(*_args, **_kwargs):
        yield "event: done\ndata: {}\n\n"

    svc.messaging.stream_message = _fake_stream

    assert await svc.list_available_videos(mock_async_session, user_id) == "videos"
    assert svc.get_chat_greeting(user=SimpleNamespace(), name_override="Sam") == "greeting"
    assert await svc.create_session(mock_async_session, user_id, CreateChatSessionRequest()) == "created"
    assert await svc.list_sessions(mock_async_session, user_id) == "listed"
    assert await svc.get_session(mock_async_session, user_id, session_id) == "detail"
    await svc.delete_session(mock_async_session, user_id, session_id)
    assert await svc.archive_session(mock_async_session, user_id, session_id) == "archived"
    assert await svc.toggle_pin_session(mock_async_session, user_id, session_id) == "pinned"
    assert await svc.rename_session(mock_async_session, user_id, session_id, "New") == "renamed"
    assert await svc.update_session_scope(mock_async_session, user_id, session_id, UpdateSessionScopeRequest()) == "scoped"
    assert await svc.create_or_get_share_link(mock_async_session, user_id, session_id) == "shared"
    assert await svc.revoke_share_link(mock_async_session, user_id, session_id) == "revoked"
    assert await svc.get_public_shared_chat(mock_async_session, "tok") == "public"
    assert await svc.fork_shared_chat(mock_async_session, "tok", user_id) == "forked"
    assert await svc._find_shared_session(mock_async_session, "tok") == "found"
    assert await svc.send_message(mock_async_session, user_id, session_id, SendMessageRequest(message="hi")) == "sent"

    streamed = [c async for c in svc.stream_message(mock_async_session, user_id, session_id, SendMessageRequest(message="hi"))]
    assert streamed == ["event: done\ndata: {}\n\n"]
