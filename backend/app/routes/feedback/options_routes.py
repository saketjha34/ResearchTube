"""
Feedback form options & attachment limits route.
"""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.core.limiter import limiter
from app.schema.feedback import FeedbackOptionsResponse
from app.services.feedback import feedback_service

router = APIRouter()


@router.get(
    "/options",
    response_model=FeedbackOptionsResponse,
    summary="Get feedback dropdown options and attachment limits",
)
@limiter.limit("60/minute")
async def get_feedback_options(request: Request):
    return feedback_service.get_options()
