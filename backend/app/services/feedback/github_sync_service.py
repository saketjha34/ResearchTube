"""
Two-way GitHub Issues synchronization (pull-sync + webhook handler) for feedback tickets.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.feedback import FeedbackComment, FeedbackStatus, FeedbackTicket
from app.external_services.github_issues_service import github_issues_service
from app.services.feedback.constants import LABEL_TO_STATUS


async def sync_ticket_from_github(
    db: AsyncSession,
    ticket: FeedbackTicket,
    *,
    prefetched: Optional[tuple[dict[str, Any], list[dict[str, Any]]]] = None,
) -> None:
    """Pull-sync status, labels, and staff comments from GitHub Issues into Postgres."""
    if not github_issues_service.is_configured():
        return

    changed = False
    if not ticket.github_issue_number:
        recovered = await github_issues_service.find_issue_for_ticket(
            ticket.ticket_number, ticket.title, str(ticket.user_id)
        )
        if not recovered:
            return
        ticket.github_issue_number, ticket.github_issue_url = recovered
        changed = True

    synced = prefetched or await github_issues_service.get_issue_and_comments(
        ticket.github_issue_number
    )
    if not synced:
        if changed:
            await db.commit()
        return

    issue_data, gh_comments = synced
    now = datetime.now(timezone.utc)

    labels = [lbl.get("name", "") for lbl in issue_data.get("labels", [])]
    gh_state = issue_data.get("state")
    new_status: Optional[FeedbackStatus] = None

    if gh_state == "closed":
        if "status:closed" in labels or issue_data.get("state_reason") == "not_planned":
            new_status = FeedbackStatus.CLOSED
        else:
            new_status = FeedbackStatus.RESOLVED
        if not ticket.resolved_at:
            ticket.resolved_at = now
            changed = True
    else:
        for lbl_name in labels:
            if lbl_name in LABEL_TO_STATUS:
                new_status = LABEL_TO_STATUS[lbl_name]
                break
        if (
            new_status
            in (
                FeedbackStatus.OPEN,
                FeedbackStatus.IN_PROGRESS,
                FeedbackStatus.WAITING_ON_USER,
            )
            and ticket.resolved_at is not None
        ):
            ticket.resolved_at = None
            changed = True

    if new_status and new_status != ticket.status:
        ticket.status = new_status
        if new_status in (FeedbackStatus.RESOLVED, FeedbackStatus.CLOSED) and not ticket.resolved_at:
            ticket.resolved_at = now
        db.add(
            FeedbackComment(
                ticket_id=ticket.id,
                is_staff_reply=True,
                message=f"Ticket status updated to '{new_status.value.replace('_', ' ')}'.",
                status_changed_to=new_status,
            )
        )
        changed = True

    existing_res = await db.execute(
        select(FeedbackComment.external_comment_id).where(
            FeedbackComment.ticket_id == ticket.id,
            FeedbackComment.external_comment_id.isnot(None),
        )
    )
    known_ext_ids = {row[0] for row in existing_res.all()}

    latest_staff_body: Optional[str] = None
    for c in gh_comments:
        ext_id = str(c.get("id") or "")
        body = (c.get("body") or "").strip()
        if (
            not body
            or body.startswith("**User Follow-up")
            or body.startswith("**Closed by User")
            or body.startswith("**Reopened by User")
        ):
            continue
        latest_staff_body = body
        if ext_id and ext_id in known_ext_ids:
            continue
        db.add(
            FeedbackComment(
                ticket_id=ticket.id,
                is_staff_reply=True,
                message=body,
                external_comment_id=ext_id or None,
            )
        )
        changed = True

    if (
        ticket.status in (FeedbackStatus.RESOLVED, FeedbackStatus.CLOSED)
        and latest_staff_body
        and not ticket.resolution_note
    ):
        ticket.resolution_note = latest_staff_body
        changed = True

    if changed:
        ticket.updated_at = now
        await db.commit()


async def sync_user_tickets_from_github(db: AsyncSession, user_id: UUID) -> None:
    """Concurrently fetch and sync a user's GitHub-linked tickets."""
    if not github_issues_service.is_configured():
        return

    # Auto-heal any recent tickets whose GitHub issue creation timed out before saving issue_number
    unlinked_res = await db.execute(
        select(FeedbackTicket)
        .where(
            FeedbackTicket.user_id == user_id,
            FeedbackTicket.github_issue_number.is_(None),
        )
        .order_by(desc(FeedbackTicket.created_at))
        .limit(5)
    )
    for ut in unlinked_res.scalars().all():
        recovered = await github_issues_service.find_issue_for_ticket(
            ut.ticket_number, ut.title, str(ut.user_id)
        )
        if recovered:
            ut.github_issue_number, ut.github_issue_url = recovered
            await db.commit()

    sync_res = await db.execute(
        select(FeedbackTicket)
        .where(
            FeedbackTicket.user_id == user_id,
            FeedbackTicket.github_issue_number.isnot(None),
        )
        .order_by(desc(FeedbackTicket.updated_at))
        .limit(20)
    )
    sync_tickets = list(sync_res.scalars().all())
    if not sync_tickets:
        return

    fetched = await asyncio.gather(
        *(
            github_issues_service.get_issue_and_comments(t.github_issue_number)  # type: ignore[arg-type]
            for t in sync_tickets
        ),
        return_exceptions=True,
    )
    for t, result in zip(sync_tickets, fetched):
        if isinstance(result, tuple):
            await sync_ticket_from_github(db, t, prefetched=result)


async def handle_github_webhook(
    db: AsyncSession,
    event_type: str,
    payload: dict[str, Any],
) -> dict[str, str]:
    """Sync status changes and staff replies from GitHub Issues webhooks back to Postgres."""
    issue = payload.get("issue")
    if not issue:
        return {"status": "ignored", "reason": "no_issue_payload"}

    issue_number = issue.get("number")
    ticket = await db.scalar(
        select(FeedbackTicket).where(FeedbackTicket.github_issue_number == issue_number)
    )
    if not ticket:
        return {"status": "ignored", "reason": "ticket_not_found"}

    action = payload.get("action")
    now = datetime.now(timezone.utc)

    if event_type == "issues":
        new_status: Optional[FeedbackStatus] = None
        if action == "closed":
            reason = issue.get("state_reason")
            new_status = (
                FeedbackStatus.CLOSED
                if reason == "not_planned"
                else FeedbackStatus.RESOLVED
            )
            ticket.resolved_at = now
        elif action == "reopened":
            new_status = FeedbackStatus.OPEN
            ticket.resolved_at = None
        elif action in ("labeled", "unlabeled"):
            labels = [lbl.get("name", "") for lbl in issue.get("labels", [])]
            for lbl_name in labels:
                if lbl_name in LABEL_TO_STATUS:
                    new_status = LABEL_TO_STATUS[lbl_name]
                    if new_status in (FeedbackStatus.RESOLVED, FeedbackStatus.CLOSED):
                        ticket.resolved_at = ticket.resolved_at or now
                    break

        if new_status and new_status != ticket.status:
            ticket.status = new_status
            db.add(
                FeedbackComment(
                    ticket_id=ticket.id,
                    is_staff_reply=True,
                    message=f"Ticket status updated to '{new_status.value}'.",
                    status_changed_to=new_status,
                )
            )
            await db.commit()
            return {"status": "synced", "ticket_status": new_status.value}

    elif event_type == "issue_comment" and action == "created":
        comment_data = payload.get("comment", {})
        body = (comment_data.get("body") or "").strip()
        ext_id = str(comment_data.get("id") or "")

        if (
            not body
            or body.startswith("**User Follow-up")
            or body.startswith("**Closed by User")
            or body.startswith("**Reopened by User")
        ):
            return {"status": "ignored", "reason": "echo_or_empty"}

        existing = await db.scalar(
            select(FeedbackComment).where(FeedbackComment.external_comment_id == ext_id)
        )
        if existing:
            return {"status": "ignored", "reason": "duplicate_comment"}

        db.add(
            FeedbackComment(
                ticket_id=ticket.id,
                is_staff_reply=True,
                message=body,
                external_comment_id=ext_id or None,
            )
        )
        if ticket.status in (FeedbackStatus.RESOLVED, FeedbackStatus.CLOSED) and not ticket.resolution_note:
            ticket.resolution_note = body
        ticket.updated_at = now
        await db.commit()
        return {"status": "synced", "comment_id": ext_id}

    return {"status": "ignored", "reason": f"unhandled_{event_type}_{action}"}
