"""
Feedback ticket interaction routes (follow-up comments and user self-close).
"""

from __future__ import annotations

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.limiter import limiter
from app.db.database import get_db
from app.db.models.user import User
from app.schema.feedback import (
    AddFeedbackCommentRequest,
    CloseFeedbackTicketRequest,
    FeedbackCommentResponse,
    FeedbackTicketDetailResponse,
    ReopenFeedbackTicketRequest,
)
from app.services.auth.security_deps import get_current_user
from app.services.feedback import feedback_service

router = APIRouter()


@router.post(
    "/tickets/{ticket_id}/comments",
    response_model=FeedbackCommentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a follow-up comment to your ticket",
)
@limiter.limit("20/minute")
async def add_ticket_comment(
    request: Request,
    ticket_id: UUID,
    payload: AddFeedbackCommentRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await feedback_service.add_user_comment(
        db=db,
        user=current_user,
        ticket_id=ticket_id,
        message=payload.message,
    )


@router.patch(
    "/tickets/{ticket_id}/close",
    response_model=FeedbackTicketDetailResponse,
    summary="Close your own feedback ticket",
)
@limiter.limit("20/minute")
async def close_my_ticket(
    request: Request,
    ticket_id: UUID,
    payload: Optional[CloseFeedbackTicketRequest] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await feedback_service.close_my_ticket(
        db=db,
        user=current_user,
        ticket_id=ticket_id,
        reason=payload.reason if payload else None,
    )


@router.patch(
    "/tickets/{ticket_id}/reopen",
    response_model=FeedbackTicketDetailResponse,
    summary="Reopen a resolved or closed feedback ticket",
)
@limiter.limit("20/minute")
async def reopen_my_ticket(
    request: Request,
    ticket_id: UUID,
    payload: Optional[ReopenFeedbackTicketRequest] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await feedback_service.reopen_my_ticket(
        db=db,
        user=current_user,
        ticket_id=ticket_id,
        reason=payload.reason if payload else None,
    )
