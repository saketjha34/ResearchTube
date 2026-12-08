"""Unit tests for app.services.feedback.feedback_service."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.db.models.feedback import (
    FeedbackCategory,
    FeedbackProductArea,
    FeedbackSeverity,
    FeedbackStatus,
)
from app.services.feedback.feedback_service import FeedbackService


def _sample_ticket_obj(
    *,
    user_id=None,
    status=FeedbackStatus.OPEN,
    github_issue_number=10,
    attachments=None,
):
    now = datetime.now(timezone.utc)
    return SimpleNamespace(
        id=uuid4(),
        ticket_number="RT-0001",
        user_id=user_id or uuid4(),
        product_area=FeedbackProductArea.CHAT,
        category=FeedbackCategory.CHAT_RAG_ISSUE,
        severity=FeedbackSeverity.MEDIUM,
        status=status,
        title="Hallucinated citation",
        description="Citation points to wrong timestamp.",
        steps_to_reproduce=None,
        page_url="/chat/123",
        research_run_id=None,
        chat_session_id=None,
        chat_message_id=None,
        langsmith_trace_id=None,
        github_issue_number=github_issue_number,
        github_issue_url="https://github.com/owner/repo/issues/10" if github_issue_number else None,
        resolution_note=None,
        resolved_at=None,
        created_at=now,
        updated_at=now,
        attachments=attachments or [],
        comments=[],
    )


def test_get_options_returns_expected_sections():
    svc = FeedbackService()
    opts = svc.get_options()
    assert len(opts.categories) >= 5
    assert len(opts.severities) == 4
    assert len(opts.product_areas) == 5
    assert len(opts.statuses) == 5
    assert "image/png" in opts.allowed_mime_types


@pytest.mark.anyio
async def test_create_ticket_happy_path(mock_async_session):
    svc = FeedbackService()
    user = SimpleNamespace(id=uuid4(), username="alice", email="alice@example.com")
    loaded_ticket = _sample_ticket_obj(user_id=user.id)

    mock_async_session.scalar = AsyncMock(return_value=1)
    with (
        patch(
            "app.services.feedback.feedback_service.validate_attachments",
            new_callable=AsyncMock,
            return_value=[],
        ),
        patch(
            "app.services.feedback.feedback_service.upload_ticket_attachments",
            new_callable=AsyncMock,
            return_value=[],
        ),
        patch(
            "app.services.feedback.feedback_service.github_issues_service.create_issue",
            new_callable=AsyncMock,
            return_value=(10, "https://github.com/owner/repo/issues/10"),
        ),
        patch.object(svc, "_load_ticket_detail", new_callable=AsyncMock, return_value=loaded_ticket),
    ):
        res = await svc.create_ticket(
            mock_async_session,
            user,
            title="Hallucinated citation",
            description="Citation points to wrong timestamp.",
            category=FeedbackCategory.CHAT_RAG_ISSUE,
            severity=FeedbackSeverity.MEDIUM,
            product_area=FeedbackProductArea.CHAT,
        )

    assert res.ticket_number == "RT-0001"
    assert res.github_issue_number == 10
    mock_async_session.scalar.assert_awaited_once()
    mock_async_session.commit.assert_awaited_once()


@pytest.mark.anyio
async def test_close_and_reopen_my_ticket(mock_async_session):
    svc = FeedbackService()
    user = SimpleNamespace(id=uuid4(), username="alice", email="alice@example.com")
    ticket = _sample_ticket_obj(user_id=user.id, status=FeedbackStatus.OPEN)

    with (
        patch.object(svc, "_load_ticket_detail", new_callable=AsyncMock, return_value=ticket),
        patch(
            "app.services.feedback.feedback_service.github_issues_service.close_issue",
            new_callable=AsyncMock,
        ) as mock_close,
        patch(
            "app.services.feedback.feedback_service.github_issues_service.reopen_issue",
            new_callable=AsyncMock,
        ) as mock_reopen,
    ):
        closed_res = await svc.close_my_ticket(mock_async_session, user, ticket.id, "Fixed")
        assert closed_res.status == FeedbackStatus.CLOSED
        mock_close.assert_awaited_once()

        reopened_res = await svc.reopen_my_ticket(mock_async_session, user, ticket.id, "Came back")
        assert reopened_res.status == FeedbackStatus.OPEN
        mock_reopen.assert_awaited_once()


@pytest.mark.anyio
async def test_reopen_open_ticket_raises_400(mock_async_session):
    svc = FeedbackService()
    user = SimpleNamespace(id=uuid4(), username="alice", email="alice@example.com")
    ticket = _sample_ticket_obj(user_id=user.id, status=FeedbackStatus.OPEN)

    with patch.object(svc, "_load_ticket_detail", new_callable=AsyncMock, return_value=ticket):
        with pytest.raises(HTTPException) as exc:
            await svc.reopen_my_ticket(mock_async_session, user, ticket.id)
    assert exc.value.status_code == 400


@pytest.mark.anyio
async def test_add_user_comment_blocks_resolved_and_closed(mock_async_session):
    svc = FeedbackService()
    user = SimpleNamespace(id=uuid4(), username="alice", email="alice@example.com")

    for locked_status in (FeedbackStatus.RESOLVED, FeedbackStatus.CLOSED):
        mock_async_session.scalar = AsyncMock(
            return_value=_sample_ticket_obj(user_id=user.id, status=locked_status)
        )
        with pytest.raises(HTTPException) as exc:
            await svc.add_user_comment(mock_async_session, user, uuid4(), "Still broken?")
        assert exc.value.status_code == 400


@pytest.mark.anyio
async def test_add_user_comment_happy_path(mock_async_session):
    svc = FeedbackService()
    user = SimpleNamespace(id=uuid4(), username="alice", email="alice@example.com")
    ticket = _sample_ticket_obj(user_id=user.id, status=FeedbackStatus.OPEN)
    mock_async_session.scalar = AsyncMock(return_value=ticket)

    now = datetime.now(timezone.utc)

    async def _refresh(obj):
        obj.id = uuid4()
        obj.created_at = now

    mock_async_session.refresh = AsyncMock(side_effect=_refresh)

    with patch(
        "app.services.feedback.feedback_service.github_issues_service.add_comment",
        new_callable=AsyncMock,
        return_value="901",
    ):
        res = await svc.add_user_comment(mock_async_session, user, ticket.id, "More details")

    assert res.message == "More details"
    assert res.is_staff_reply is False


@pytest.mark.anyio
async def test_delete_my_ticket_cleans_up_supabase_objects(mock_async_session):
    svc = FeedbackService()
    user = SimpleNamespace(id=uuid4(), username="alice", email="alice@example.com")
    att = SimpleNamespace(s3_key="tickets/RT-0001/shot.png")
    ticket = _sample_ticket_obj(user_id=user.id, status=FeedbackStatus.RESOLVED, attachments=[att])
    mock_async_session.delete = AsyncMock()

    with (
        patch.object(svc, "_load_ticket_detail", new_callable=AsyncMock, return_value=ticket),
        patch(
            "app.services.feedback.feedback_service.supabase_storage.is_configured",
            return_value=True,
        ),
        patch(
            "app.services.feedback.feedback_service.supabase_storage.delete_object",
            new_callable=AsyncMock,
        ) as mock_del_obj,
        patch(
            "app.services.feedback.feedback_service.settings",
            SimpleNamespace(SUPABASE_FEEDBACK_BUCKET="feedback-attachments"),
        ),
    ):
        res = await svc.delete_my_ticket(mock_async_session, user, ticket.id)

    assert res == {"status": "deleted", "id": str(ticket.id)}
    mock_del_obj.assert_awaited_once_with(
        bucket="feedback-attachments",
        object_key="tickets/RT-0001/shot.png",
    )
    mock_async_session.delete.assert_awaited_once_with(ticket)
    mock_async_session.commit.assert_awaited_once()
