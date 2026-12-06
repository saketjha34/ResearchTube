"""Unit tests for app.routes.feedback (options, tickets, comments, close, reopen, delete)."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.limiter import limiter
from app.db.database import get_db
from app.db.models.feedback import (
    FeedbackCategory,
    FeedbackProductArea,
    FeedbackSeverity,
    FeedbackStatus,
)
from app.main import app
from app.schema.feedback import (
    FeedbackCommentResponse,
    FeedbackTicketDetailResponse,
    FeedbackTicketListResponse,
    FeedbackTicketSummaryResponse,
)
from app.services.auth.security_deps import get_current_user


def _ticket_detail(ticket_id=None, status=FeedbackStatus.OPEN) -> FeedbackTicketDetailResponse:
    now = datetime.now(timezone.utc)
    return FeedbackTicketDetailResponse(
        id=ticket_id or uuid4(),
        ticket_number="RT-0001",
        product_area=FeedbackProductArea.CHAT,
        category=FeedbackCategory.CHAT_RAG_ISSUE,
        severity=FeedbackSeverity.MEDIUM,
        status=status,
        title="Test ticket",
        description="Detailed description",
        created_at=now,
        updated_at=now,
        attachments=[],
        comments=[],
    )


def test_get_feedback_options_route():
    prev_enabled = limiter.enabled
    limiter.enabled = False
    try:
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/feedback/options")
        assert resp.status_code == 200
        body = resp.json()
        assert "categories" in body
        assert "severities" in body
        assert "product_areas" in body
        assert client.post("/feedback/options").status_code == 405
    finally:
        limiter.enabled = prev_enabled


def test_feedback_ticket_crud_and_action_routes(mock_async_session):
    prev_enabled = limiter.enabled
    limiter.enabled = False
    user = SimpleNamespace(id=uuid4(), username="alice", email="alice@example.com")
    tid = uuid4()
    detail = _ticket_detail(ticket_id=tid)
    now = datetime.now(timezone.utc)
    summary = FeedbackTicketSummaryResponse(
        id=tid,
        ticket_number="RT-0001",
        product_area=FeedbackProductArea.CHAT,
        category=FeedbackCategory.CHAT_RAG_ISSUE,
        severity=FeedbackSeverity.MEDIUM,
        status=FeedbackStatus.OPEN,
        title="Test ticket",
        created_at=now,
        updated_at=now,
    )
    list_resp = FeedbackTicketListResponse(tickets=[summary], total=1, page=1, page_size=20)
    comment_resp = FeedbackCommentResponse(
        id=uuid4(),
        ticket_id=tid,
        is_staff_reply=False,
        message="Follow-up",
        created_at=now,
    )

    app.dependency_overrides[get_db] = lambda: mock_async_session
    app.dependency_overrides[get_current_user] = lambda: user

    try:
        client = TestClient(app, raise_server_exceptions=False)

        with patch(
            "app.routes.feedback.ticket_routes.feedback_service.create_ticket",
            new_callable=AsyncMock,
            return_value=detail,
        ):
            resp = client.post(
                "/feedback/tickets",
                data={
                    "title": "Test ticket",
                    "description": "Detailed description",
                    "category": "chat_rag_issue",
                    "severity": "medium",
                    "product_area": "chat",
                },
            )
        assert resp.status_code == 201
        assert resp.json()["ticket_number"] == "RT-0001"

        # Validation error: title too short
        bad_resp = client.post(
            "/feedback/tickets",
            data={"title": "ab", "description": "valid description", "category": "bug"},
        )
        assert bad_resp.status_code == 422

        with patch(
            "app.routes.feedback.ticket_routes.feedback_service.list_my_tickets",
            new_callable=AsyncMock,
            return_value=list_resp,
        ):
            assert client.get("/feedback/tickets").status_code == 200

        with patch(
            "app.routes.feedback.ticket_routes.feedback_service.get_my_ticket_detail",
            new_callable=AsyncMock,
            return_value=detail,
        ):
            assert client.get(f"/feedback/tickets/{tid}").status_code == 200
        assert client.get("/feedback/tickets/not-a-uuid").status_code == 422

        with patch(
            "app.routes.feedback.ticket_actions_routes.feedback_service.add_user_comment",
            new_callable=AsyncMock,
            return_value=comment_resp,
        ):
            c_resp = client.post(
                f"/feedback/tickets/{tid}/comments",
                json={"message": "Follow-up"},
            )
        assert c_resp.status_code == 201

        with patch(
            "app.routes.feedback.ticket_actions_routes.feedback_service.close_my_ticket",
            new_callable=AsyncMock,
            return_value=_ticket_detail(ticket_id=tid, status=FeedbackStatus.CLOSED),
        ):
            close_resp = client.patch(f"/feedback/tickets/{tid}/close", json={"reason": "Done"})
        assert close_resp.status_code == 200
        assert close_resp.json()["status"] == "closed"

        with patch(
            "app.routes.feedback.ticket_actions_routes.feedback_service.reopen_my_ticket",
            new_callable=AsyncMock,
            return_value=_ticket_detail(ticket_id=tid, status=FeedbackStatus.OPEN),
        ):
            reopen_resp = client.patch(f"/feedback/tickets/{tid}/reopen", json={"reason": "Back"})
        assert reopen_resp.status_code == 200
        assert reopen_resp.json()["status"] == "open"

        with patch(
            "app.routes.feedback.ticket_routes.feedback_service.delete_my_ticket",
            new_callable=AsyncMock,
            return_value={"status": "deleted", "id": str(tid)},
        ):
            del_resp = client.delete(f"/feedback/tickets/{tid}")
        assert del_resp.status_code == 200
        assert del_resp.json()["status"] == "deleted"

        # Auth enforcement
        app.dependency_overrides.pop(get_current_user, None)
        assert client.get("/feedback/tickets").status_code == 401
        assert client.delete(f"/feedback/tickets/{tid}").status_code == 401
    finally:
        app.dependency_overrides.clear()
        limiter.enabled = prev_enabled
