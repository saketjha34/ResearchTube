"""
GitHubIssuesService — Two-way sync between ResearchTube feedback tickets and a private GitHub Issues repo.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
from typing import Any

import httpx
import structlog

from app.core.config import settings

_logger = structlog.get_logger("github_issues_service")
_GITHUB_API_BASE = "https://api.github.com"


class GitHubIssuesService:
    """Singleton service for creating/commenting on GitHub Issues and verifying webhooks."""

    _instance: "GitHubIssuesService | None" = None

    def __new__(cls) -> "GitHubIssuesService":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def is_configured(self) -> bool:
        return bool(settings.GITHUB_FEEDBACK_REPO and settings.GITHUB_FEEDBACK_TOKEN)

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {settings.GITHUB_FEEDBACK_TOKEN}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    @staticmethod
    def _build_issue_body(
        *,
        ticket_number: str,
        user_id: str,
        username: str | None,
        user_email: str,
        product_area: str,
        category: str,
        severity: str,
        description: str,
        steps_to_reproduce: str | None,
        page_url: str | None,
        research_run_id: str | None,
        chat_session_id: str | None,
        chat_message_id: str | None,
        langsmith_trace_id: str | None,
        attachments: list[dict[str, Any]],
    ) -> str:
        lines = [
            f"### Ticket `{ticket_number}`",
            "",
            "| Field | Value |",
            "|---|---|",
            f"| **User ID** | `{user_id}` |",
            f"| **Username** | `{username or 'N/A'}` |",
            f"| **Email** | `{user_email}` |",
            f"| **Product Area** | `{product_area}` |",
            f"| **Category** | `{category}` |",
            f"| **Severity** | `{severity}` |",
        ]
        if page_url:
            lines.append(f"| **Page URL** | `{page_url}` |")
        if research_run_id:
            lines.append(f"| **Research Run ID** | `{research_run_id}` |")
        if chat_session_id:
            lines.append(f"| **Chat Session ID** | `{chat_session_id}` |")
        if chat_message_id:
            lines.append(f"| **Chat Message ID** | `{chat_message_id}` |")
        if langsmith_trace_id:
            lines.append(f"| **LangSmith Trace ID** | `{langsmith_trace_id}` |")

        lines.extend(["", "### Description", description])

        if steps_to_reproduce:
            lines.extend(["", "### Steps to Reproduce", steps_to_reproduce])

        if attachments:
            lines.extend(["", "### Attachments"])
            for att in attachments:
                name = att["file_name"]
                url = att["file_url"]
                ctype = att["content_type"]
                if ctype.startswith("image/"):
                    lines.append(f"- **{name}**\n\n  ![{name}]({url})")
                else:
                    lines.append(f"- [{name}]({url}) (`{ctype}`)")

        return "\n".join(lines)

    async def create_issue(
        self,
        *,
        ticket_number: str,
        title: str,
        user_id: str,
        username: str | None,
        user_email: str,
        product_area: str,
        category: str,
        severity: str,
        description: str,
        steps_to_reproduce: str | None = None,
        page_url: str | None = None,
        research_run_id: str | None = None,
        chat_session_id: str | None = None,
        chat_message_id: str | None = None,
        langsmith_trace_id: str | None = None,
        attachments: list[dict[str, Any]] | None = None,
    ) -> tuple[int, str] | None:
        """Create a GitHub Issue for the ticket and return `(issue_number, html_url)`."""
        if not self.is_configured():
            _logger.info("feedback.github_not_configured_skipping")
            return None

        repo = settings.GITHUB_FEEDBACK_REPO
        body = self._build_issue_body(
            ticket_number=ticket_number,
            user_id=user_id,
            username=username,
            user_email=user_email,
            product_area=product_area,
            category=category,
            severity=severity,
            description=description,
            steps_to_reproduce=steps_to_reproduce,
            page_url=page_url,
            research_run_id=research_run_id,
            chat_session_id=chat_session_id,
            chat_message_id=chat_message_id,
            langsmith_trace_id=langsmith_trace_id,
            attachments=attachments or [],
        )
        labels = [
            f"area:{product_area}",
            f"category:{category}",
            f"severity:{severity}",
            "status:open",
        ]
        payload = {
            "title": f"[{ticket_number}] {title}",
            "body": body,
            "labels": labels,
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    f"{_GITHUB_API_BASE}/repos/{repo}/issues",
                    headers=self._headers(),
                    json=payload,
                )
                resp.raise_for_status()
                data = resp.json()
                return int(data["number"]), str(data["html_url"])
        except Exception as exc:
            _logger.warning(
                "feedback.github_create_issue_failed",
                ticket_number=ticket_number,
                error=repr(exc),
            )
            if isinstance(exc, httpx.TimeoutException):
                await asyncio.sleep(1.0)
                return await self.find_issue_for_ticket(ticket_number, title, user_id)
            return None

    async def find_issue_for_ticket(
        self,
        ticket_number: str,
        title: str,
        user_id: str,
    ) -> tuple[int, str] | None:
        """Recover a GitHub Issue created during a timed-out request by matching title and user_id."""
        if not self.is_configured():
            return None

        repo = settings.GITHUB_FEEDBACK_REPO
        expected_title = f"[{ticket_number}] {title}".strip()
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.get(
                    f"{_GITHUB_API_BASE}/repos/{repo}/issues",
                    headers=self._headers(),
                    params={"state": "all", "per_page": 30, "sort": "created", "direction": "desc"},
                )
                resp.raise_for_status()
                for issue in resp.json():
                    if issue.get("pull_request"):
                        continue
                    issue_title = (issue.get("title") or "").strip()
                    issue_body = issue.get("body") or ""
                    if issue_title == expected_title and user_id in issue_body:
                        return int(issue["number"]), str(issue["html_url"])
        except Exception as exc:
            _logger.warning(
                "feedback.github_find_issue_failed",
                ticket_number=ticket_number,
                error=repr(exc),
            )
        return None

    async def add_comment(
        self,
        issue_number: int,
        author_label: str,
        message: str,
    ) -> str | None:
        """Post a user follow-up comment onto the linked GitHub Issue."""
        if not self.is_configured():
            return None

        repo = settings.GITHUB_FEEDBACK_REPO
        body = f"**User Follow-up (`{author_label}`):**\n\n{message}"
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    f"{_GITHUB_API_BASE}/repos/{repo}/issues/{issue_number}/comments",
                    headers=self._headers(),
                    json={"body": body},
                )
                resp.raise_for_status()
                return str(resp.json()["id"])
        except Exception as exc:
            _logger.warning(
                "feedback.github_add_comment_failed",
                issue_number=issue_number,
                error=str(exc),
            )
            return None

    async def get_issue_and_comments(
        self,
        issue_number: int,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]] | None:
        """Fetch live issue state/labels and comments from GitHub for pull-sync."""
        if not self.is_configured():
            return None

        repo = settings.GITHUB_FEEDBACK_REPO
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                issue_resp, comments_resp = await asyncio.gather(
                    client.get(
                        f"{_GITHUB_API_BASE}/repos/{repo}/issues/{issue_number}",
                        headers=self._headers(),
                    ),
                    client.get(
                        f"{_GITHUB_API_BASE}/repos/{repo}/issues/{issue_number}/comments",
                        headers=self._headers(),
                        params={"per_page": 100},
                    ),
                )
                issue_resp.raise_for_status()
                comments_resp.raise_for_status()
                return issue_resp.json(), comments_resp.json()
        except Exception as exc:
            _logger.warning(
                "feedback.github_pull_sync_failed",
                issue_number=issue_number,
                error=str(exc),
            )
            return None

    async def close_issue(
        self,
        issue_number: int,
        author_label: str,
        reason: str | None = None,
    ) -> None:
        """Close the linked GitHub Issue when the user closes their own ticket."""
        if not self.is_configured():
            return

        repo = settings.GITHUB_FEEDBACK_REPO
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                if reason:
                    await client.post(
                        f"{_GITHUB_API_BASE}/repos/{repo}/issues/{issue_number}/comments",
                        headers=self._headers(),
                        json={"body": f"**Closed by User (`{author_label}`):**\n\n{reason}"},
                    )
                resp = await client.patch(
                    f"{_GITHUB_API_BASE}/repos/{repo}/issues/{issue_number}",
                    headers=self._headers(),
                    json={"state": "closed", "state_reason": "not_planned"},
                )
                resp.raise_for_status()
        except Exception as exc:
            _logger.warning(
                "feedback.github_close_issue_failed",
                issue_number=issue_number,
                error=str(exc),
            )

    async def reopen_issue(
        self,
        issue_number: int,
        author_label: str,
        reason: str | None = None,
    ) -> None:
        """Reopen the linked GitHub Issue when the user reopens a resolved/closed ticket."""
        if not self.is_configured():
            return

        repo = settings.GITHUB_FEEDBACK_REPO
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                if reason:
                    await client.post(
                        f"{_GITHUB_API_BASE}/repos/{repo}/issues/{issue_number}/comments",
                        headers=self._headers(),
                        json={"body": f"**Reopened by User (`{author_label}`):**\n\n{reason}"},
                    )
                issue_resp = await client.get(
                    f"{_GITHUB_API_BASE}/repos/{repo}/issues/{issue_number}",
                    headers=self._headers(),
                )
                existing_labels = []
                if issue_resp.status_code == 200:
                    existing_labels = [
                        lbl.get("name", "")
                        for lbl in issue_resp.json().get("labels", [])
                        if lbl.get("name")
                        and not str(lbl.get("name")).startswith("status:")
                    ]
                existing_labels.append("status:open")
                resp = await client.patch(
                    f"{_GITHUB_API_BASE}/repos/{repo}/issues/{issue_number}",
                    headers=self._headers(),
                    json={"state": "open", "labels": existing_labels},
                )
                resp.raise_for_status()
        except Exception as exc:
            _logger.warning(
                "feedback.github_reopen_issue_failed",
                issue_number=issue_number,
                error=repr(exc),
            )

    @staticmethod
    def verify_webhook_signature(body: bytes, signature_header: str | None) -> bool:
        """Verify GitHub HMAC SHA-256 webhook signature (`X-Hub-Signature-256`)."""
        secret = settings.GITHUB_FEEDBACK_WEBHOOK_SECRET
        if not secret or not signature_header:
            return False
        expected = "sha256=" + hmac.new(
            secret.encode("utf-8"), body, hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected, signature_header.strip())


github_issues_service = GitHubIssuesService()
