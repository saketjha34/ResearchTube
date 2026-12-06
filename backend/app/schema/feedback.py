"""Pydantic schemas for the Feedback & Ticketing API."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.db.models.feedback import (
    FeedbackCategory,
    FeedbackProductArea,
    FeedbackSeverity,
    FeedbackStatus,
)


class FeedbackOptionItem(BaseModel):
    value: str
    label: str
    description: str


class FeedbackOptionsResponse(BaseModel):
    categories: List[FeedbackOptionItem]
    severities: List[FeedbackOptionItem]
    product_areas: List[FeedbackOptionItem]
    statuses: List[FeedbackOptionItem]
    max_attachments: int
    max_file_size_mb: int
    allowed_mime_types: List[str]


class FeedbackAttachmentResponse(BaseModel):
    id: UUID
    file_name: str
    content_type: str
    file_size_bytes: int
    file_url: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FeedbackCommentResponse(BaseModel):
    id: UUID
    ticket_id: UUID
    author_id: Optional[UUID] = None
    is_staff_reply: bool
    message: str
    status_changed_to: Optional[FeedbackStatus] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AddFeedbackCommentRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class CloseFeedbackTicketRequest(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=1000)


class ReopenFeedbackTicketRequest(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=1000)


class FeedbackTicketSummaryResponse(BaseModel):
    id: UUID
    ticket_number: str
    product_area: FeedbackProductArea
    category: FeedbackCategory
    severity: FeedbackSeverity
    status: FeedbackStatus
    title: str
    research_run_id: Optional[UUID] = None
    chat_session_id: Optional[UUID] = None
    chat_message_id: Optional[UUID] = None
    resolution_note: Optional[str] = None
    resolved_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FeedbackTicketDetailResponse(FeedbackTicketSummaryResponse):
    description: str
    steps_to_reproduce: Optional[str] = None
    page_url: Optional[str] = None
    langsmith_trace_id: Optional[str] = None
    github_issue_number: Optional[int] = None
    github_issue_url: Optional[str] = None
    attachments: List[FeedbackAttachmentResponse] = []
    comments: List[FeedbackCommentResponse] = []


class FeedbackTicketListResponse(BaseModel):
    tickets: List[FeedbackTicketSummaryResponse]
    total: int
    page: int
    page_size: int
