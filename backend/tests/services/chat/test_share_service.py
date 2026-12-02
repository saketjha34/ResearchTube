"""Unit tests for app.services.chat.share_service."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.db.models.chat import ChatMessage, ChatSession
from app.services.chat.share_service import ShareService


def _fake_session_obj(**overrides):
    now = datetime.now(timezone.utc)
    defaults = {
        "id": uuid4(),
        "user_id": uuid4(),
        "title": "Shared Thread",
        "scope_mode": "none",
        "video_id": None,
        "research_run_id": None,
        "is_archived": False,
        "is_pinned": False,
        "is_shared": False,
        "share_token": None,
        "shared_at": None,
        "message_count": 1,
        "created_at": now,
        "updated_at": now,
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


@pytest.mark.anyio
async def test_create_or_get_and_revoke_share_link(mock_async_session):
    mock_async_session.refresh = AsyncMock()
    svc = ShareService()
    user_id = uuid4()
    chat_session = _fake_session_obj(user_id=user_id, share_token=None)

    with patch(
        "app.services.chat.share_service.get_session_or_404",
        new_callable=AsyncMock,
        return_value=chat_session,
    ):
        resp = await svc.create_or_get_share_link(mock_async_session, user_id, chat_session.id)
        assert resp.is_shared is True
        assert resp.share_token
        assert resp.share_url == f"/share/chat/{resp.share_token}"

        revoked = await svc.revoke_share_link(mock_async_session, user_id, chat_session.id)
        assert revoked.is_shared is False


@pytest.mark.anyio
async def test_find_shared_session_exact_ci_and_ocr_fallback(mock_async_session):
    svc = ShareService()
    target = _fake_session_obj(share_token="abcZ123", is_shared=True)

    res_none = MagicMock()
    res_none.scalar_one_or_none.return_value = None
    res_found = MagicMock()
    res_found.scalar_one_or_none.return_value = target

    # Exact miss -> CI miss -> '7'->'Z' candidate hits
    mock_async_session.execute.side_effect = [res_none, res_none, res_found]
    found = await svc.find_shared_session(mock_async_session, "  abc7123  ")
    assert found is target

    # All miss -> returns None
    mock_async_session.execute.side_effect = [res_none, res_none]
    assert await svc.find_shared_session(mock_async_session, "plain") is None


@pytest.mark.anyio
async def test_get_public_shared_chat_found_and_404(mock_async_session):
    svc = ShareService()

    with patch.object(svc, "find_shared_session", new_callable=AsyncMock, return_value=None):
        with pytest.raises(HTTPException) as exc:
            await svc.get_public_shared_chat(mock_async_session, "missing")
    assert exc.value.status_code == 404

    vid_id = uuid4()
    now = datetime.now(timezone.utc)
    shared = _fake_session_obj(video_id=vid_id, share_token="tok1", shared_at=now, is_shared=True)
    video_res = MagicMock()
    video_res.scalar_one_or_none.return_value = SimpleNamespace(title="Video Title", video_id="yt1")
    msg_res = MagicMock()
    msg_res.scalars.return_value.all.return_value = [
        SimpleNamespace(
            id=uuid4(),
            session_id=shared.id,
            role="assistant",
            content="Answer",
            sources=None,
            created_at=now,
        )
    ]
    mock_async_session.execute.side_effect = [video_res, msg_res]

    with patch.object(svc, "find_shared_session", new_callable=AsyncMock, return_value=shared):
        public_resp = await svc.get_public_shared_chat(mock_async_session, "tok1")

    assert public_resp.video_title == "Video Title"
    assert public_resp.youtube_video_id == "yt1"
    assert len(public_resp.messages) == 1
    assert public_resp.messages[0].content == "Answer"


@pytest.mark.anyio
async def test_fork_shared_chat_found_and_404(mock_async_session):
    svc = ShareService()

    with patch.object(svc, "find_shared_session", new_callable=AsyncMock, return_value=None):
        with pytest.raises(HTTPException) as exc:
            await svc.fork_shared_chat(mock_async_session, "missing", uuid4())
    assert exc.value.status_code == 404

    orig = _fake_session_obj(title="Original Chat")
    orig_msgs = [
        SimpleNamespace(role="user", content="Q1", sources=None),
        SimpleNamespace(role="assistant", content="A1", sources="[]"),
    ]
    msg_res = MagicMock()
    msg_res.scalars.return_value.all.return_value = orig_msgs
    mock_async_session.execute.return_value = msg_res

    added = []

    def _capture_add(obj):
        if isinstance(obj, ChatSession) and obj.id is None:
            obj.id = uuid4()
        added.append(obj)

    mock_async_session.add.side_effect = _capture_add

    async def _refresh(obj):
        if getattr(obj, "created_at", None) is None:
            obj.created_at = datetime.now(timezone.utc)

    mock_async_session.refresh = AsyncMock(side_effect=_refresh)

    with patch.object(svc, "find_shared_session", new_callable=AsyncMock, return_value=orig):
        fork_resp = await svc.fork_shared_chat(mock_async_session, "tok1", uuid4())

    assert fork_resp.title == "Original Chat (Fork)"
    assert fork_resp.message_count == 2
    assert sum(1 for x in added if isinstance(x, ChatMessage)) == 2
    mock_async_session.flush.assert_awaited_once()
    mock_async_session.commit.assert_awaited_once()
