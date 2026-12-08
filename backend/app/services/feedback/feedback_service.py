"""
FeedbackService — Orchestrates user feedback ticket CRUD and delegates attachment
handling and GitHub Issues synchronization to focused sub-modules.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import desc, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
import structlog

from app.core.config import settings
from app.db.models.feedback import (
    FeedbackCategory,
    FeedbackComment,
    FeedbackProductArea,
    FeedbackSeverity,
    FeedbackStatus,
    FeedbackTicket,
)
from app.db.models.user import User
from app.external_services.github_issues_service import github_issues_service
from app.storage.supabase_storage import supabase_storage
from app.schema.feedback import (
    FeedbackCommentResponse,
    FeedbackOptionsResponse,
    FeedbackTicketDetailResponse,
    FeedbackTicketListResponse,
    FeedbackTicketSummaryResponse,
)
from app.services.feedback.attachment_service import (
    upload_ticket_attachments,
    validate_attachments,
)
from app.services.feedback.constants import get_feedback_options
from app.services.feedback.github_sync_service import (
    handle_github_webhook as _handle_github_webhook,
    sync_ticket_from_github,
    sync_user_tickets_from_github,
)

_logger = structlog.get_logger("feedback_service")


class FeedbackService:
    """Singleton service for feedback tickets, attachments, and GitHub sync."""

    _instance: "FeedbackService | None" = None

    def __new__(cls) -> "FeedbackService":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    @staticmethod
    def get_options() -> FeedbackOptionsResponse:
        return get_feedback_options()

    async def _next_ticket_number(self, db: AsyncSession) -> str:
        """Allocate a monotonic, concurrency-safe ticket number from Postgres SEQUENCE."""
        seq_val = await db.scalar(text("SELECT nextval('feedback_ticket_number_seq')"))
        return f"RT-{int(seq_val or 1):04d}"

    async def _load_ticket_detail(
        self, db: AsyncSession, ticket_id: UUID
    ) -> FeedbackTicket | None:
        stmt = (
            select(FeedbackTicket)
            .options(
                selectinload(FeedbackTicket.attachments),
                selectinload(FeedbackTicket.comments),
            )
            .where(FeedbackTicket.id == ticket_id)
        )
        return await db.scalar(stmt)

    async def create_ticket(
        self,
        db: AsyncSession,
        user: User,
        *,
        title: str,
        description: str,
        category: FeedbackCategory,
        severity: FeedbackSeverity,
        product_area: FeedbackProductArea,
        steps_to_reproduce: Optional[str] = None,
        page_url: Optional[str] = None,
        research_run_id: Optional[UUID] = None,
        chat_session_id: Optional[UUID] = None,
        chat_message_id: Optional[UUID] = None,
        langsmith_trace_id: Optional[str] = None,
        client_metadata: Optional[str] = None,
        files: list[UploadFile] | None = None,
    ) -> FeedbackTicketDetailResponse:
        validated_files = await validate_attachments(files)

        ticket_number = await self._next_ticket_number(db)
        ticket = FeedbackTicket(
            ticket_number=ticket_number,
            user_id=user.id,
            product_area=product_area,
            category=category,
            severity=severity,
            status=FeedbackStatus.OPEN,
            title=title.strip(),
            description=description.strip(),
            steps_to_reproduce=steps_to_reproduce.strip() if steps_to_reproduce else None,
            page_url=page_url.strip() if page_url else None,
            research_run_id=research_run_id,
            chat_session_id=chat_session_id,
            chat_message_id=chat_message_id,
            langsmith_trace_id=langsmith_trace_id.strip() if langsmith_trace_id else None,
            client_metadata=client_metadata,
        )
        db.add(ticket)
        await db.flush()

        attachment_meta_for_github = await upload_ticket_attachments(
            db,
            ticket_id=ticket.id,
            ticket_number=ticket_number,
            validated_files=validated_files,
        )

        issue_res = await github_issues_service.create_issue(
            ticket_number=ticket_number,
            title=ticket.title,
            user_id=str(user.id),
            username=user.username,
            user_email=user.email,
            product_area=product_area.value,
            category=category.value,
            severity=severity.value,
            description=ticket.description,
            steps_to_reproduce=ticket.steps_to_reproduce,
            page_url=ticket.page_url,
            research_run_id=str(research_run_id) if research_run_id else None,
            chat_session_id=str(chat_session_id) if chat_session_id else None,
            chat_message_id=str(chat_message_id) if chat_message_id else None,
            langsmith_trace_id=ticket.langsmith_trace_id,
            attachments=attachment_meta_for_github,
        )
        if issue_res:
            ticket.github_issue_number, ticket.github_issue_url = issue_res

        await db.commit()
        loaded = await self._load_ticket_detail(db, ticket.id)
        _logger.info(
            "feedback.ticket_created",
            ticket_number=ticket_number,
            user_id=str(user.id),
            github_issue_number=ticket.github_issue_number,
        )
        return FeedbackTicketDetailResponse.model_validate(loaded)

    async def list_my_tickets(
        self,
        db: AsyncSession,
        user_id: UUID,
        *,
        status_filter: Optional[FeedbackStatus] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> FeedbackTicketListResponse:
        await sync_user_tickets_from_github(db, user_id)

        base_filter = [FeedbackTicket.user_id == user_id]
        if status_filter is not None:
            base_filter.append(FeedbackTicket.status == status_filter)

        total = await db.scalar(select(func.count(FeedbackTicket.id)).where(*base_filter)) or 0
        offset = (page - 1) * page_size
        res = await db.execute(
            select(FeedbackTicket)
            .where(*base_filter)
            .order_by(desc(FeedbackTicket.created_at))
            .offset(offset)
            .limit(page_size)
        )
        tickets = res.scalars().all()
        return FeedbackTicketListResponse(
            tickets=[FeedbackTicketSummaryResponse.model_validate(t) for t in tickets],
            total=total,
            page=page,
            page_size=page_size,
        )

    async def get_my_ticket_detail(
        self,
        db: AsyncSession,
        user_id: UUID,
        ticket_id: UUID,
    ) -> FeedbackTicketDetailResponse:
        ticket = await self._load_ticket_detail(db, ticket_id)
        if not ticket or ticket.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Feedback ticket not found.",
            )
        await sync_ticket_from_github(db, ticket)
        ticket = await self._load_ticket_detail(db, ticket_id)
        return FeedbackTicketDetailResponse.model_validate(ticket)

    async def close_my_ticket(
        self,
        db: AsyncSession,
        user: User,
        ticket_id: UUID,
        reason: Optional[str] = None,
    ) -> FeedbackTicketDetailResponse:
        ticket = await self._load_ticket_detail(db, ticket_id)
        if not ticket or ticket.user_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Feedback ticket not found.",
            )
        if ticket.status == FeedbackStatus.CLOSED:
            return FeedbackTicketDetailResponse.model_validate(ticket)

        now = datetime.now(timezone.utc)
        clean_reason = reason.strip() if reason and reason.strip() else "Closed by user."
        ticket.status = FeedbackStatus.CLOSED
        ticket.resolved_at = ticket.resolved_at or now
        ticket.resolution_note = clean_reason

        db.add(
            FeedbackComment(
                ticket_id=ticket.id,
                author_id=user.id,
                is_staff_reply=False,
                message=f"Ticket closed by user: {clean_reason}",
                status_changed_to=FeedbackStatus.CLOSED,
            )
        )

        if ticket.github_issue_number:
            await github_issues_service.close_issue(
                ticket.github_issue_number,
                user.username or user.email,
                reason.strip() if reason and reason.strip() else None,
            )

        await db.commit()
        ticket = await self._load_ticket_detail(db, ticket_id)
        return FeedbackTicketDetailResponse.model_validate(ticket)

    async def reopen_my_ticket(
        self,
        db: AsyncSession,
        user: User,
        ticket_id: UUID,
        reason: Optional[str] = None,
    ) -> FeedbackTicketDetailResponse:
        ticket = await self._load_ticket_detail(db, ticket_id)
        if not ticket or ticket.user_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Feedback ticket not found.",
            )
        if ticket.status not in (FeedbackStatus.RESOLVED, FeedbackStatus.CLOSED):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only resolved or closed tickets can be reopened.",
            )

        clean_reason = reason.strip() if reason and reason.strip() else "Reopened by user."
        ticket.status = FeedbackStatus.OPEN
        ticket.resolved_at = None
        ticket.updated_at = datetime.now(timezone.utc)

        db.add(
            FeedbackComment(
                ticket_id=ticket.id,
                author_id=user.id,
                is_staff_reply=False,
                message=f"Ticket reopened by user: {clean_reason}",
                status_changed_to=FeedbackStatus.OPEN,
            )
        )

        if ticket.github_issue_number:
            await github_issues_service.reopen_issue(
                ticket.github_issue_number,
                user.username or user.email,
                reason.strip() if reason and reason.strip() else None,
            )

        await db.commit()
        ticket = await self._load_ticket_detail(db, ticket_id)
        return FeedbackTicketDetailResponse.model_validate(ticket)

    async def add_user_comment(
        self,
        db: AsyncSession,
        user: User,
        ticket_id: UUID,
        message: str,
    ) -> FeedbackCommentResponse:
        ticket = await db.scalar(
            select(FeedbackTicket).where(
                FeedbackTicket.id == ticket_id,
                FeedbackTicket.user_id == user.id,
            )
        )
        if not ticket:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Feedback ticket not found.",
            )
        if ticket.status in (FeedbackStatus.RESOLVED, FeedbackStatus.CLOSED):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot add replies to a {ticket.status.value} ticket.",
            )

        ext_id: str | None = None
        if ticket.github_issue_number:
            author_label = user.username or user.email
            ext_id = await github_issues_service.add_comment(
                ticket.github_issue_number, author_label, message.strip()
            )

        comment = FeedbackComment(
            ticket_id=ticket.id,
            author_id=user.id,
            is_staff_reply=False,
            message=message.strip(),
            external_comment_id=ext_id,
        )
        db.add(comment)
        await db.commit()
        await db.refresh(comment)
        return FeedbackCommentResponse.model_validate(comment)

    async def delete_my_ticket(
        self,
        db: AsyncSession,
        user: User,
        ticket_id: UUID,
    ) -> dict[str, str]:
        ticket = await self._load_ticket_detail(db, ticket_id)
        if not ticket or ticket.user_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Feedback ticket not found.",
            )

        if supabase_storage.is_configured() and settings.SUPABASE_FEEDBACK_BUCKET:
            s3_keys = [att.s3_key for att in ticket.attachments if att.s3_key]
            if s3_keys:
                await asyncio.gather(
                    *(
                        supabase_storage.delete_object(
                            bucket=settings.SUPABASE_FEEDBACK_BUCKET,
                            object_key=key,
                        )
                        for key in s3_keys
                    ),
                    return_exceptions=True,
                )

        await db.delete(ticket)
        await db.commit()
        return {"status": "deleted", "id": str(ticket_id)}

    async def handle_github_webhook(
        self,
        db: AsyncSession,
        event_type: str,
        payload: dict[str, Any],
    ) -> dict[str, str]:
        return await _handle_github_webhook(db, event_type, payload)


feedback_service = FeedbackService()
