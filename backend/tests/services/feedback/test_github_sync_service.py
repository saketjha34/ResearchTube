"""Unit tests for app.services.feedback.github_sync_service."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.db.models.feedback import FeedbackStatus
from app.services.feedback.github_sync_service import (
    handle_github_webhook,
    sync_ticket_from_github,
    sync_user_tickets_from_github,
)


def _scalar_result(rows):
    res = MagicMock()
    res.all.return_value = rows
    res.scalars.return_value.all.return_value = rows
    return res


@pytest.mark.anyio
async def test_sync_ticket_from_github_updates_status_and_staff_comment(mock_async_session):
    ticket = SimpleNamespace(
        id=uuid4(),
        user_id=uuid4(),
        ticket_number="RT-0001",
        title="Bug report",
        github_issue_number=10,
        github_issue_url="https://github.com/owner/repo/issues/10",
        status=FeedbackStatus.OPEN,
        resolved_at=None,
        resolution_note=None,
        updated_at=datetime.now(timezone.utc),
    )
    mock_async_session.execute = AsyncMock(return_value=_scalar_result([("known-1",)]))

    prefetched = (
        {"state": "open", "labels": [{"name": "status:in_progress"}]},
        [
            {"id": "known-1", "body": "Already seen"},
            {"id": "echo-1", "body": "**User Follow-up (`alice`):**\n\nhi"},
            {"id": "staff-2", "body": "We are investigating this."},
        ],
    )

    with patch(
        "app.services.feedback.github_sync_service.github_issues_service.is_configured",
        return_value=True,
    ):
        await sync_ticket_from_github(mock_async_session, ticket, prefetched=prefetched)

    assert ticket.status == FeedbackStatus.IN_PROGRESS
    assert mock_async_session.add.call_count == 2
    mock_async_session.commit.assert_awaited_once()


@pytest.mark.anyio
async def test_sync_user_tickets_auto_heals_unlinked_ticket(mock_async_session):
    user_id = uuid4()
    unlinked = SimpleNamespace(
        id=uuid4(),
        user_id=user_id,
        ticket_number="RT-0001",
        title="Bug report",
        github_issue_number=None,
        github_issue_url=None,
        status=FeedbackStatus.OPEN,
        resolved_at=None,
        resolution_note=None,
        updated_at=datetime.now(timezone.utc),
    )
    mock_async_session.execute = AsyncMock(
        side_effect=[
            _scalar_result([unlinked]),
            _scalar_result([unlinked]),
            _scalar_result([]),
        ]
    )

    with (
        patch(
            "app.services.feedback.github_sync_service.github_issues_service.is_configured",
            return_value=True,
        ),
        patch(
            "app.services.feedback.github_sync_service.github_issues_service.find_issue_for_ticket",
            new_callable=AsyncMock,
            return_value=(10, "https://github.com/owner/repo/issues/10"),
        ),
        patch(
            "app.services.feedback.github_sync_service.github_issues_service.get_issue_and_comments",
            new_callable=AsyncMock,
            return_value=({"state": "closed", "labels": []}, [{"id": "99", "body": "Fixed!"}]),
        ),
    ):
        await sync_user_tickets_from_github(mock_async_session, user_id)

    assert unlinked.github_issue_number == 10
    assert unlinked.status == FeedbackStatus.RESOLVED
    assert unlinked.resolution_note == "Fixed!"


@pytest.mark.anyio
async def test_handle_github_webhook_issues_and_comments(mock_async_session):
    ticket = SimpleNamespace(
        id=uuid4(),
        github_issue_number=10,
        status=FeedbackStatus.OPEN,
        resolved_at=None,
        resolution_note=None,
        updated_at=datetime.now(timezone.utc),
    )
    mock_async_session.scalar = AsyncMock(return_value=ticket)

    res_status = await handle_github_webhook(
        mock_async_session,
        "issues",
        {
            "action": "labeled",
            "issue": {"number": 10, "labels": [{"name": "status:waiting_on_user"}]},
        },
    )
    assert res_status == {"status": "synced", "ticket_status": "waiting_on_user"}
    assert ticket.status == FeedbackStatus.WAITING_ON_USER

    mock_async_session.scalar = AsyncMock(side_effect=[ticket, None])
    res_comment = await handle_github_webhook(
        mock_async_session,
        "issue_comment",
        {
            "action": "created",
            "issue": {"number": 10},
            "comment": {"id": 555, "body": "Please share logs"},
        },
    )
    assert res_comment == {"status": "synced", "comment_id": "555"}
