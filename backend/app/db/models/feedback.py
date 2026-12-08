"""
Feedback DB Models.

Defines the persistent database schema for user feedback & issue reporting:
    - feedback_tickets:     Raised tickets with category, severity, context IDs, and GitHub sync metadata
    - feedback_attachments: Screenshot/log files uploaded to Supabase S3
    - feedback_comments:    User <-> GitHub staff reply timeline
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING, List, Optional
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum as SQLEnum,
    ForeignKey,
    Integer,
    Sequence,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base

FEEDBACK_TICKET_SEQ = Sequence(
    "feedback_ticket_number_seq",
    metadata=Base.metadata,
    start=1,
    increment=1,
)

if TYPE_CHECKING:
    from app.db.models.user import User


# ============================================================
# ENUMS
# ============================================================


class FeedbackProductArea(str, Enum):
    """Product surface where the feedback or issue originated."""

    RESEARCH = "research"
    CHAT = "chat"
    SANDBOX = "sandbox"
    AUTH_PROFILE = "auth_profile"
    GENERAL = "general"


class FeedbackCategory(str, Enum):
    """Dropdown category selected by the user."""

    BUG = "bug"
    RESEARCH_QUALITY = "research_quality"
    CHAT_RAG_ISSUE = "chat_rag_issue"
    TRANSCRIPT_ERROR = "transcript_error"
    SANDBOX_ERROR = "sandbox_error"
    UI_UX = "ui_ux"
    FEATURE_REQUEST = "feature_request"
    ACCOUNT_AUTH = "account_auth"
    OTHER = "other"


class FeedbackSeverity(str, Enum):
    """Severity / priority selected for the ticket."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class FeedbackStatus(str, Enum):
    """Ticket lifecycle status synced with GitHub Issues."""

    OPEN = "open"
    IN_PROGRESS = "in_progress"
    WAITING_ON_USER = "waiting_on_user"
    RESOLVED = "resolved"
    CLOSED = "closed"


# ============================================================
# FEEDBACK TICKET
# ============================================================


class FeedbackTicket(Base):
    """Persistent support/feedback ticket raised by an authenticated user."""

    __tablename__ = "feedback_tickets"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    ticket_number: Mapped[str] = mapped_column(
        String(20),
        unique=True,
        nullable=False,
        index=True,
    )

    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    product_area: Mapped[FeedbackProductArea] = mapped_column(
        SQLEnum(FeedbackProductArea),
        default=FeedbackProductArea.GENERAL,
        nullable=False,
        index=True,
    )

    category: Mapped[FeedbackCategory] = mapped_column(
        SQLEnum(FeedbackCategory),
        nullable=False,
        index=True,
    )

    severity: Mapped[FeedbackSeverity] = mapped_column(
        SQLEnum(FeedbackSeverity),
        default=FeedbackSeverity.MEDIUM,
        nullable=False,
    )

    status: Mapped[FeedbackStatus] = mapped_column(
        SQLEnum(FeedbackStatus),
        default=FeedbackStatus.OPEN,
        nullable=False,
        index=True,
    )

    title: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    steps_to_reproduce: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )

    page_url: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
    )

    # Optional context links
    research_run_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("research_runs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    chat_session_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("chat_sessions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    chat_message_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("chat_messages.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # GitHub Issues dashboard sync
    github_issue_number: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        index=True,
    )

    github_issue_url: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )

    # Observability correlation
    langsmith_trace_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        nullable=True,
    )

    client_metadata: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )

    # Resolution fields synced from GitHub
    resolution_note: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )

    resolved_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Relationships
    user: Mapped["User"] = relationship(
        back_populates="feedback_tickets",
    )

    attachments: Mapped[List["FeedbackAttachment"]] = relationship(
        back_populates="ticket",
        cascade="all, delete-orphan",
        order_by="FeedbackAttachment.created_at",
    )

    comments: Mapped[List["FeedbackComment"]] = relationship(
        back_populates="ticket",
        cascade="all, delete-orphan",
        order_by="FeedbackComment.created_at",
    )


# ============================================================
# FEEDBACK ATTACHMENT
# ============================================================


class FeedbackAttachment(Base):
    """Screenshot or log file uploaded to Supabase S3 for a feedback ticket."""

    __tablename__ = "feedback_attachments"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    ticket_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("feedback_tickets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    file_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    content_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    file_size_bytes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    s3_key: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    file_url: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    ticket: Mapped["FeedbackTicket"] = relationship(
        back_populates="attachments",
    )


# ============================================================
# FEEDBACK COMMENT
# ============================================================


class FeedbackComment(Base):
    """Timeline entry / reply between the user and GitHub Issues staff."""

    __tablename__ = "feedback_comments"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    ticket_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("feedback_tickets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    author_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    is_staff_reply: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    message: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    status_changed_to: Mapped[Optional[FeedbackStatus]] = mapped_column(
        SQLEnum(FeedbackStatus),
        nullable=True,
    )

    external_comment_id: Mapped[Optional[str]] = mapped_column(
        String(100),
        unique=True,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    ticket: Mapped["FeedbackTicket"] = relationship(
        back_populates="comments",
    )
