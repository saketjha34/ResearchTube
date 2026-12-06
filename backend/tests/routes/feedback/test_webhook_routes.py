"""Unit tests for app.routes.feedback.webhook_routes."""

from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.core.limiter import limiter
from app.db.database import get_db
from app.main import app


def test_github_webhook_signature_and_dispatch(mock_async_session):
    prev_enabled = limiter.enabled
    limiter.enabled = False
    app.dependency_overrides[get_db] = lambda: mock_async_session

    try:
        client = TestClient(app, raise_server_exceptions=False)

        with patch(
            "app.routes.feedback.webhook_routes.github_issues_service.verify_webhook_signature",
            return_value=False,
        ):
            unauth = client.post(
                "/feedback/webhooks/github",
                content=b'{"action":"labeled"}',
                headers={"X-GitHub-Event": "issues"},
            )
        assert unauth.status_code == 401

        with patch(
            "app.routes.feedback.webhook_routes.github_issues_service.verify_webhook_signature",
            return_value=True,
        ):
            bad_json = client.post(
                "/feedback/webhooks/github",
                content=b"not-json",
                headers={"X-GitHub-Event": "issues", "X-Hub-Signature-256": "sha256=ok"},
            )
        assert bad_json.status_code == 400

        with (
            patch(
                "app.routes.feedback.webhook_routes.github_issues_service.verify_webhook_signature",
                return_value=True,
            ),
            patch(
                "app.routes.feedback.webhook_routes.feedback_service.handle_github_webhook",
                new_callable=AsyncMock,
                return_value={"status": "synced", "ticket_status": "in_progress"},
            ) as mock_handler,
        ):
            ok = client.post(
                "/feedback/webhooks/github",
                content=b'{"action":"labeled"}',
                headers={"X-GitHub-Event": "issues", "X-Hub-Signature-256": "sha256=ok"},
            )
        assert ok.status_code == 200
        assert ok.json() == {"status": "synced", "ticket_status": "in_progress"}
        mock_handler.assert_awaited_once()
    finally:
        app.dependency_overrides.clear()
        limiter.enabled = prev_enabled
