"""
Feedback attachment validation and Supabase Storage upload helpers.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.models.feedback import FeedbackAttachment
from app.services.feedback.constants import ALLOWED_ATTACHMENT_TYPES
from app.storage.supabase_storage import supabase_storage


async def validate_attachments(files: list[UploadFile] | None) -> list[tuple[str, str, bytes]]:
    """Validate uploaded attachment count, MIME type, non-empty payload, and size."""
    upload_files = [f for f in (files or []) if f and f.filename]
    max_files = settings.FEEDBACK_MAX_ATTACHMENTS
    max_bytes = settings.FEEDBACK_MAX_FILE_SIZE_MB * 1024 * 1024

    if len(upload_files) > max_files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"You can attach at most {max_files} files per ticket.",
        )

    validated: list[tuple[str, str, bytes]] = []
    for f in upload_files:
        content_type = (f.content_type or "application/octet-stream").lower()
        if content_type not in ALLOWED_ATTACHMENT_TYPES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Unsupported file type '{content_type}'. "
                    f"Allowed: {', '.join(sorted(ALLOWED_ATTACHMENT_TYPES))}."
                ),
            )
        data = await f.read()
        if not data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Attachment '{f.filename}' is empty.",
            )
        if len(data) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Attachment '{f.filename}' exceeds the {settings.FEEDBACK_MAX_FILE_SIZE_MB} MB limit.",
            )
        validated.append((f.filename or "attachment", content_type, data))
    return validated


async def upload_ticket_attachments(
    db: AsyncSession,
    *,
    ticket_id: UUID,
    ticket_number: str,
    validated_files: list[tuple[str, str, bytes]],
) -> list[dict[str, Any]]:
    """Upload validated attachments to Supabase S3 and stage ORM rows."""
    attachment_meta: list[dict[str, Any]] = []
    for fname, ctype, data in validated_files:
        try:
            safe_name = supabase_storage.sanitize_filename(fname)
            object_key = f"tickets/{ticket_number}/{uuid4().hex}_{safe_name}"
            s3_key, file_url = await supabase_storage.upload_bytes(
                bucket=settings.SUPABASE_FEEDBACK_BUCKET,
                object_key=object_key,
                data=data,
                content_type=ctype,
                public_base_url=settings.SUPABASE_PUBLIC_STORAGE_BASE_URL,
            )
        except Exception as exc:
            await db.rollback()
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Failed to upload attachment '{fname}' to storage: {exc}",
            )

        db.add(
            FeedbackAttachment(
                ticket_id=ticket_id,
                file_name=fname,
                content_type=ctype,
                file_size_bytes=len(data),
                s3_key=s3_key,
                file_url=file_url,
            )
        )
        attachment_meta.append(
            {"file_name": fname, "content_type": ctype, "file_url": file_url}
        )
    return attachment_meta
