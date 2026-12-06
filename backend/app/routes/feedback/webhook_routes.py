"""
GitHub Webhook route for syncing issue status & staff replies back to Postgres.
"""

from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.external_services.github_issues_service import github_issues_service
from app.services.feedback import feedback_service

router = APIRouter()


@router.post(
    "/webhooks/github",
    include_in_schema=False,
)
async def github_feedback_webhook(
    request: Request,
    x_github_event: Optional[str] = Header(default=None),
    x_hub_signature_256: Optional[str] = Header(default=None),
    db: AsyncSession = Depends(get_db),
):
    raw_body = await request.body()
    if not github_issues_service.verify_webhook_signature(raw_body, x_hub_signature_256):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid GitHub webhook signature.",
        )

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON payload.",
        )

    return await feedback_service.handle_github_webhook(
        db=db,
        event_type=x_github_event or "",
        payload=payload,
    )
