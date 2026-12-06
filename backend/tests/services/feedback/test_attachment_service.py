"""Unit tests for app.services.feedback.attachment_service."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.services.feedback.attachment_service import (
    upload_ticket_attachments,
    validate_attachments,
)


def _mock_upload(filename: str, content_type: str, data: bytes) -> MagicMock:
    upload = MagicMock()
    upload.filename = filename
    upload.content_type = content_type
    upload.read = AsyncMock(return_value=data)
    return upload


@pytest.mark.anyio
async def test_validate_attachments_accepts_valid_files():
    files = [_mock_upload("shot.png", "image/png", b"abc")]
    result = await validate_attachments(files)
    assert result == [("shot.png", "image/png", b"abc")]


@pytest.mark.anyio
async def test_validate_attachments_rejects_too_many_files():
    files = [_mock_upload(f"{i}.png", "image/png", b"a") for i in range(4)]
    with pytest.raises(HTTPException) as exc:
        await validate_attachments(files)
    assert exc.value.status_code == 400


@pytest.mark.anyio
async def test_validate_attachments_rejects_unsupported_mime():
    files = [_mock_upload("bad.exe", "application/x-msdownload", b"a")]
    with pytest.raises(HTTPException) as exc:
        await validate_attachments(files)
    assert exc.value.status_code == 400
    assert "Unsupported file type" in exc.value.detail


@pytest.mark.anyio
async def test_validate_attachments_rejects_empty_and_oversized():
    with pytest.raises(HTTPException) as exc_empty:
        await validate_attachments([_mock_upload("empty.png", "image/png", b"")])
    assert exc_empty.value.status_code == 400

    oversized = b"x" * (6 * 1024 * 1024)
    with pytest.raises(HTTPException) as exc_big:
        await validate_attachments([_mock_upload("big.png", "image/png", oversized)])
    assert exc_big.value.status_code == 400


@pytest.mark.anyio
async def test_upload_ticket_attachments_success_and_rollback_on_error(mock_async_session):
    ticket_id = uuid4()
    with (
        patch(
            "app.services.feedback.attachment_service.settings",
            SimpleNamespace(
                SUPABASE_FEEDBACK_BUCKET="feedback-attachments",
                SUPABASE_PUBLIC_STORAGE_BASE_URL="https://cdn.example.com",
            ),
        ),
        patch(
            "app.services.feedback.attachment_service.supabase_storage.upload_bytes",
            new_callable=AsyncMock,
            return_value=("tickets/RT-0001/a.png", "https://cdn.example.com/a.png"),
        ),
    ):
        meta = await upload_ticket_attachments(
            mock_async_session,
            ticket_id=ticket_id,
            ticket_number="RT-0001",
            validated_files=[("a.png", "image/png", b"123")],
        )

    assert meta == [
        {"file_name": "a.png", "content_type": "image/png", "file_url": "https://cdn.example.com/a.png"}
    ]
    mock_async_session.add.assert_called_once()

    with (
        patch(
            "app.services.feedback.attachment_service.settings",
            SimpleNamespace(
                SUPABASE_FEEDBACK_BUCKET="feedback-attachments",
                SUPABASE_PUBLIC_STORAGE_BASE_URL="",
            ),
        ),
        patch(
            "app.services.feedback.attachment_service.supabase_storage.upload_bytes",
            new_callable=AsyncMock,
            side_effect=RuntimeError("S3 down"),
        ),
    ):
        with pytest.raises(HTTPException) as exc:
            await upload_ticket_attachments(
                mock_async_session,
                ticket_id=ticket_id,
                ticket_number="RT-0001",
                validated_files=[("a.png", "image/png", b"123")],
            )
    assert exc.value.status_code == 502
    mock_async_session.rollback.assert_awaited_once()
