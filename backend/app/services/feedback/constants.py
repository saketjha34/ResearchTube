"""
Feedback constants, dropdown options metadata, and GitHub label mappings.
"""

from __future__ import annotations

from app.core.config import settings
from app.db.models.feedback import (
    FeedbackCategory,
    FeedbackProductArea,
    FeedbackSeverity,
    FeedbackStatus,
)
from app.schema.feedback import FeedbackOptionItem, FeedbackOptionsResponse

ALLOWED_ATTACHMENT_TYPES = {
    "image/png",
    "image/jpeg",
    "image/webp",
    "text/plain",
    "application/json",
}

LABEL_TO_STATUS = {
    "status:open": FeedbackStatus.OPEN,
    "status:in_progress": FeedbackStatus.IN_PROGRESS,
    "status:waiting_on_user": FeedbackStatus.WAITING_ON_USER,
    "status:resolved": FeedbackStatus.RESOLVED,
    "status:closed": FeedbackStatus.CLOSED,
}


def get_feedback_options() -> FeedbackOptionsResponse:
    """Return dropdown options and attachment limits for the feedback form."""
    return FeedbackOptionsResponse(
        categories=[
            FeedbackOptionItem(value=FeedbackCategory.BUG.value, label="Bug / Crash", description="Broken button, HTTP 500 error, or unexpected crash"),
            FeedbackOptionItem(value=FeedbackCategory.RESEARCH_QUALITY.value, label="Research Quality", description="Irrelevant videos, inaccurate ranking, or weak report"),
            FeedbackOptionItem(value=FeedbackCategory.CHAT_RAG_ISSUE.value, label="Chat / RAG Issue", description="Hallucinated answer, missing citations, or wrong video scope"),
            FeedbackOptionItem(value=FeedbackCategory.TRANSCRIPT_ERROR.value, label="Transcript Error", description="Missing transcript, wrong language, or failed extraction"),
            FeedbackOptionItem(value=FeedbackCategory.SANDBOX_ERROR.value, label="Code Sandbox Error", description="Python/C++ execution timeout, compile error, or missing output"),
            FeedbackOptionItem(value=FeedbackCategory.UI_UX.value, label="UI / UX Issue", description="Layout overlap, responsiveness, or navigation issue"),
            FeedbackOptionItem(value=FeedbackCategory.FEATURE_REQUEST.value, label="Feature Request", description="Suggestion for a new feature or workflow improvement"),
            FeedbackOptionItem(value=FeedbackCategory.ACCOUNT_AUTH.value, label="Account & Auth", description="Login, Google OAuth, password reset, or session issue"),
            FeedbackOptionItem(value=FeedbackCategory.OTHER.value, label="Other", description="General feedback or anything else"),
        ],
        severities=[
            FeedbackOptionItem(value=FeedbackSeverity.LOW.value, label="Low", description="Minor cosmetic issue or suggestion"),
            FeedbackOptionItem(value=FeedbackSeverity.MEDIUM.value, label="Medium", description="Partial issue with a workaround"),
            FeedbackOptionItem(value=FeedbackSeverity.HIGH.value, label="High", description="Major feature broken"),
            FeedbackOptionItem(value=FeedbackSeverity.CRITICAL.value, label="Critical", description="App unusable or data loss"),
        ],
        product_areas=[
            FeedbackOptionItem(value=FeedbackProductArea.RESEARCH.value, label="Research", description="YouTube Research pipeline & reports"),
            FeedbackOptionItem(value=FeedbackProductArea.CHAT.value, label="Chat", description="Conversational RAG chat"),
            FeedbackOptionItem(value=FeedbackProductArea.SANDBOX.value, label="Sandbox", description="Python & C++ code interpreter"),
            FeedbackOptionItem(value=FeedbackProductArea.AUTH_PROFILE.value, label="Account & Profile", description="Authentication & profile settings"),
            FeedbackOptionItem(value=FeedbackProductArea.GENERAL.value, label="General", description="General application feedback"),
        ],
        statuses=[
            FeedbackOptionItem(value=FeedbackStatus.OPEN.value, label="Open", description="Ticket received and queued"),
            FeedbackOptionItem(value=FeedbackStatus.IN_PROGRESS.value, label="In Progress", description="Currently being investigated"),
            FeedbackOptionItem(value=FeedbackStatus.WAITING_ON_USER.value, label="Waiting on User", description="More details requested"),
            FeedbackOptionItem(value=FeedbackStatus.RESOLVED.value, label="Resolved", description="Issue fixed and verified"),
            FeedbackOptionItem(value=FeedbackStatus.CLOSED.value, label="Closed", description="Ticket closed"),
        ],
        max_attachments=settings.FEEDBACK_MAX_ATTACHMENTS,
        max_file_size_mb=settings.FEEDBACK_MAX_FILE_SIZE_MB,
        allowed_mime_types=sorted(ALLOWED_ATTACHMENT_TYPES),
    )
