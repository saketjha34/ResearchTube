"""
User-facing Feedback Ticket CRUD routes (create, list, detail, delete).
"""

from __future__ import annotations

from typing import Annotated, Any, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from pydantic import BeforeValidator, WithJsonSchema
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.limiter import limiter
from app.db.database import get_db
from app.db.models.feedback import (
    FeedbackCategory,
    FeedbackProductArea,
    FeedbackSeverity,
    FeedbackStatus,
)
from app.db.models.user import User
from app.schema.feedback import FeedbackTicketDetailResponse, FeedbackTicketListResponse
from app.services.auth.security_deps import get_current_user
from app.services.feedback import feedback_service

router = APIRouter()


def _strip_empty_file_entries(value: Any) -> Any:
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [item for item in value if item not in ("", None)]
    return value


def _parse_optional_uuid(raw: Optional[str], field_name: str) -> Optional[UUID]:
    if raw is None or not raw.strip():
        return None
    try:
        return UUID(raw.strip())
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid UUID format for '{field_name}'.",
        )


@router.post(
    "/tickets",
    response_model=FeedbackTicketDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a feedback or bug report ticket with optional screenshots",
)
@limiter.limit("10/minute")
async def create_feedback_ticket(
    request: Request,
    title: str = Form(..., min_length=3, max_length=200),
    description: str = Form(..., min_length=5, max_length=8000),
    category: FeedbackCategory = Form(...),
    severity: FeedbackSeverity = Form(default=FeedbackSeverity.MEDIUM),
    product_area: FeedbackProductArea = Form(default=FeedbackProductArea.GENERAL),
    steps_to_reproduce: Optional[str] = Form(default=None),
    page_url: Optional[str] = Form(default=None),
    research_run_id: Optional[str] = Form(default=None),
    chat_session_id: Optional[str] = Form(default=None),
    chat_message_id: Optional[str] = Form(default=None),
    langsmith_trace_id: Optional[str] = Form(default=None),
    client_metadata: Optional[str] = Form(default=None),
    files: Annotated[
        List[UploadFile],
        BeforeValidator(_strip_empty_file_entries),
        File(),
        WithJsonSchema({"type": "array", "items": {"type": "string", "format": "binary"}}),
    ] = [],
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await feedback_service.create_ticket(
        db=db,
        user=current_user,
        title=title,
        description=description,
        category=category,
        severity=severity,
        product_area=product_area,
        steps_to_reproduce=steps_to_reproduce,
        page_url=page_url,
        research_run_id=_parse_optional_uuid(research_run_id, "research_run_id"),
        chat_session_id=_parse_optional_uuid(chat_session_id, "chat_session_id"),
        chat_message_id=_parse_optional_uuid(chat_message_id, "chat_message_id"),
        langsmith_trace_id=langsmith_trace_id,
        client_metadata=client_metadata,
        files=files,
    )


@router.get(
    "/tickets",
    response_model=FeedbackTicketListResponse,
    summary="List all feedback tickets raised by the authenticated user",
)
@limiter.limit("60/minute")
async def list_my_tickets(
    request: Request,
    status_filter: Optional[FeedbackStatus] = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await feedback_service.list_my_tickets(
        db=db,
        user_id=current_user.id,
        status_filter=status_filter,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/tickets/{ticket_id}",
    response_model=FeedbackTicketDetailResponse,
    summary="Get full details, attachments, and timeline for a ticket",
)
@limiter.limit("60/minute")
async def get_my_ticket(
    request: Request,
    ticket_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await feedback_service.get_my_ticket_detail(
        db=db,
        user_id=current_user.id,
        ticket_id=ticket_id,
    )


@router.delete(
    "/tickets/{ticket_id}",
    summary="Delete a feedback ticket from your dashboard",
)
@limiter.limit("20/minute")
async def delete_my_ticket(
    request: Request,
    ticket_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await feedback_service.delete_my_ticket(
        db=db,
        user=current_user,
        ticket_id=ticket_id,
    )
