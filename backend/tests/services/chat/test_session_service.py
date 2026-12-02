"""Unit tests for app.services.chat.session_service."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.db.models.chat import ChatSession
from app.schema.chat import CreateChatSessionRequest, UpdateSessionScopeRequest
from app.services.chat.session_service import SessionService


def _fake_session_obj(**overrides):
    now = datetime.now(timezone.utc)
    defaults = {
        "id": uuid4(),
        "user_id": uuid4(),
        "title": "Test Chat",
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
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def _attach_session_refresh(mock_db):
    async def _refresh(obj):
        now = datetime.now(timezone.utc)
        if getattr(obj, "id", None) is None:
            obj.id = uuid4()
        if getattr(obj, "created_at", None) is None:
            obj.created_at = now
        if getattr(obj, "updated_at", None) is None:
            obj.updated_at = now
        if getattr(obj, "is_archived", None) is None:
            obj.is_archived = False
        if getattr(obj, "is_pinned", None) is None:
            obj.is_pinned = False
        if getattr(obj, "is_shared", None) is None:
            obj.is_shared = False
        if getattr(obj, "message_count", None) is None:
            obj.message_count = 0

    mock_db.refresh = AsyncMock(side_effect=_refresh)


@pytest.mark.anyio
async def test_create_session_video_and_default_titles(mock_async_session):
    _attach_session_refresh(mock_async_session)
    svc = SessionService()
    user_id = uuid4()
    resolved_vid = uuid4()
    mock_async_session.get = AsyncMock(return_value=SimpleNamespace(title="Learn Async Python"))

    with patch(
        "app.services.chat.session_service.resolve_and_assert_video",
        new_callable=AsyncMock,
        return_value=resolved_vid,
    ):
        resp = await svc.create_session(
            mock_async_session,
            user_id,
            CreateChatSessionRequest(scope_mode="video", video_id="dQw4w9WgXcQ"),
        )

    assert resp.title == "Chat: Learn Async Python"
    assert resp.scope_mode == "video"
    assert resp.video_id == resolved_vid

    resp_all = await svc.create_session(
        mock_async_session, user_id, CreateChatSessionRequest(scope_mode="all")
    )
    assert resp_all.title == "All Library Videos Chat"

    run_id = uuid4()
    with patch("app.services.chat.session_service.assert_run_accessible", new_callable=AsyncMock):
        resp_run = await svc.create_session(
            mock_async_session, user_id, CreateChatSessionRequest(research_run_id=run_id)
        )
    assert resp_run.title == "Research Run Chat"

    resp_none = await svc.create_session(
        mock_async_session, user_id, CreateChatSessionRequest()
    )
    assert resp_none.title == "New Chat"


@pytest.mark.anyio
async def test_list_get_and_delete_session(mock_async_session):
    svc = SessionService()
    user_id = uuid4()
    s1 = _fake_session_obj(user_id=user_id, is_pinned=True)

    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [s1]
    mock_async_session.execute.return_value = mock_result

    listed = await svc.list_sessions(mock_async_session, user_id, archived_only=True)
    assert listed.total == 1
    assert listed.sessions[0].id == s1.id

    msg = SimpleNamespace(
        id=uuid4(),
        session_id=s1.id,
        role="user",
        content="hi",
        sources=None,
        created_at=datetime.now(timezone.utc),
    )
    msg_result = MagicMock()
    msg_result.scalars.return_value.all.return_value = [msg]
    mock_async_session.execute.return_value = msg_result

    with patch(
        "app.services.chat.session_service.get_session_or_404",
        new_callable=AsyncMock,
        return_value=s1,
    ):
        detail = await svc.get_session(mock_async_session, user_id, s1.id)
        assert len(detail.messages) == 1
        assert detail.messages[0].content == "hi"

        mock_async_session.delete = AsyncMock()
        await svc.delete_session(mock_async_session, user_id, s1.id)
        mock_async_session.delete.assert_awaited_once_with(s1)
        mock_async_session.commit.assert_awaited()


@pytest.mark.anyio
async def test_archive_pin_rename_and_update_scope(mock_async_session):
    _attach_session_refresh(mock_async_session)
    svc = SessionService()
    user_id = uuid4()
    chat_session = _fake_session_obj(user_id=user_id)
    new_vid = uuid4()

    with (
        patch(
            "app.services.chat.session_service.get_session_or_404",
            new_callable=AsyncMock,
            return_value=chat_session,
        ),
        patch(
            "app.services.chat.session_service.resolve_and_assert_video",
            new_callable=AsyncMock,
            return_value=new_vid,
        ),
    ):
        archived = await svc.archive_session(mock_async_session, user_id, chat_session.id)
        assert archived.is_archived is True

        pinned = await svc.toggle_pin_session(mock_async_session, user_id, chat_session.id)
        assert pinned.is_pinned is True

        renamed = await svc.rename_session(mock_async_session, user_id, chat_session.id, "A" * 300)
        assert len(renamed.title) == 255

        scoped_vid = await svc.update_session_scope(
            mock_async_session,
            user_id,
            chat_session.id,
            UpdateSessionScopeRequest(scope_mode="video", video_id="yt123"),
        )
        assert scoped_vid.scope_mode == "video"
        assert scoped_vid.video_id == new_vid

        scoped_all = await svc.update_session_scope(
            mock_async_session,
            user_id,
            chat_session.id,
            UpdateSessionScopeRequest(scope_mode="all"),
        )
        assert scoped_all.scope_mode == "all"
        assert scoped_all.video_id is None

        scoped_none = await svc.update_session_scope(
            mock_async_session,
            user_id,
            chat_session.id,
            UpdateSessionScopeRequest(clear_video_scope=True),
        )
        assert scoped_none.scope_mode == "none"
        assert scoped_none.video_id is None
