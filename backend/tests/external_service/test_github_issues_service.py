"""Unit tests for app.external_services.github_issues_service."""

import hashlib
import hmac
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.external_services.github_issues_service import GitHubIssuesService


def _gh_settings(secret: str = "whsec_test"):
    return SimpleNamespace(
        GITHUB_FEEDBACK_REPO="owner/repo",
        GITHUB_FEEDBACK_TOKEN="ghp_test_token",
        GITHUB_FEEDBACK_WEBHOOK_SECRET=secret,
    )


def test_verify_webhook_signature():
    body = b'{"action":"labeled"}'
    sig = "sha256=" + hmac.new(b"whsec_test", body, hashlib.sha256).hexdigest()

    with patch("app.external_services.github_issues_service.settings", _gh_settings("whsec_test")):
        assert GitHubIssuesService.verify_webhook_signature(body, sig) is True
        assert GitHubIssuesService.verify_webhook_signature(body, "sha256=wrong") is False
        assert GitHubIssuesService.verify_webhook_signature(body, None) is False


@pytest.mark.anyio
async def test_create_issue_success():
    svc = GitHubIssuesService()
    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = {
        "number": 42,
        "html_url": "https://github.com/owner/repo/issues/42",
    }

    mock_client = AsyncMock()
    mock_client.__aenter__.return_value = mock_client
    mock_client.post = AsyncMock(return_value=mock_resp)

    with (
        patch("app.external_services.github_issues_service.settings", _gh_settings()),
        patch("app.external_services.github_issues_service.httpx.AsyncClient", return_value=mock_client),
    ):
        res = await svc.create_issue(
            ticket_number="RT-0001",
            title="Search broken",
            user_id="user-123",
            username="alice",
            user_email="alice@example.com",
            product_area="research",
            category="bug",
            severity="high",
            description="Crashes on submit",
        )

    assert res == (42, "https://github.com/owner/repo/issues/42")
    mock_client.post.assert_awaited_once()


@pytest.mark.anyio
async def test_create_issue_recovers_after_timeout():
    svc = GitHubIssuesService()
    mock_client = AsyncMock()
    mock_client.__aenter__.return_value = mock_client
    mock_client.post = AsyncMock(side_effect=httpx.ReadTimeout("timed out"))

    with (
        patch("app.external_services.github_issues_service.settings", _gh_settings()),
        patch("app.external_services.github_issues_service.httpx.AsyncClient", return_value=mock_client),
        patch("app.external_services.github_issues_service.asyncio.sleep", new_callable=AsyncMock),
        patch.object(
            svc,
            "find_issue_for_ticket",
            new_callable=AsyncMock,
            return_value=(10, "https://github.com/owner/repo/issues/10"),
        ) as mock_find,
    ):
        res = await svc.create_issue(
            ticket_number="RT-0001",
            title="Timeout test",
            user_id="user-123",
            username="alice",
            user_email="alice@example.com",
            product_area="chat",
            category="bug",
            severity="medium",
            description="Details",
        )

    assert res == (10, "https://github.com/owner/repo/issues/10")
    mock_find.assert_awaited_once_with("RT-0001", "Timeout test", "user-123")


@pytest.mark.anyio
async def test_reopen_issue_updates_state_and_labels():
    svc = GitHubIssuesService()
    get_resp = MagicMock()
    get_resp.status_code = 200
    get_resp.json.return_value = {
        "labels": [{"name": "status:resolved"}, {"name": "area:chat"}],
    }
    patch_resp = MagicMock()
    patch_resp.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.__aenter__.return_value = mock_client
    mock_client.post = AsyncMock(return_value=MagicMock())
    mock_client.get = AsyncMock(return_value=get_resp)
    mock_client.patch = AsyncMock(return_value=patch_resp)

    with (
        patch("app.external_services.github_issues_service.settings", _gh_settings()),
        patch("app.external_services.github_issues_service.httpx.AsyncClient", return_value=mock_client),
    ):
        await svc.reopen_issue(10, "alice", "Still happening")

    mock_client.post.assert_awaited_once()
    mock_client.patch.assert_awaited_once()
    patch_json = mock_client.patch.call_args.kwargs["json"]
    assert patch_json["state"] == "open"
    assert "status:open" in patch_json["labels"]
    assert "status:resolved" not in patch_json["labels"]
    assert "area:chat" in patch_json["labels"]


@pytest.mark.anyio
async def test_get_issue_and_comments_returns_tuple():
    svc = GitHubIssuesService()
    issue_resp = MagicMock()
    issue_resp.raise_for_status = MagicMock()
    issue_resp.json.return_value = {"number": 10, "state": "open", "labels": []}

    comments_resp = MagicMock()
    comments_resp.raise_for_status = MagicMock()
    comments_resp.json.return_value = [{"id": 1, "body": "Working on it"}]

    mock_client = AsyncMock()
    mock_client.__aenter__.return_value = mock_client
    mock_client.get = AsyncMock(side_effect=[issue_resp, comments_resp])

    with (
        patch("app.external_services.github_issues_service.settings", _gh_settings()),
        patch("app.external_services.github_issues_service.httpx.AsyncClient", return_value=mock_client),
    ):
        res = await svc.get_issue_and_comments(10)

    assert res == ({"number": 10, "state": "open", "labels": []}, [{"id": 1, "body": "Working on it"}])
