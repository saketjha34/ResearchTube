"""Unit tests for app.storage.supabase_storage."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.storage.supabase_storage import SupabaseStorageService


def test_sanitize_filename():
    svc = SupabaseStorageService()
    assert svc.sanitize_filename("../../evil file (1).png") == "evil_file_1_.png"
    assert svc.sanitize_filename("") == "file"
    assert len(svc.sanitize_filename("a" * 200 + ".png")) <= 120


def test_is_configured_checks_required_credentials():
    svc = SupabaseStorageService()
    with patch(
        "app.storage.supabase_storage.settings",
        SimpleNamespace(
            SUPABASE_S3_ENDPOINT="https://example.supabase.co/storage/v1/s3",
            SUPABASE_S3_ACCESS_KEY_ID="key-id",
            SUPABASE_S3_SECRET_ACCESS_KEY="secret",
            SUPABASE_S3_REGION="ap-northeast-1",
        ),
    ):
        assert svc.is_configured() is True

    with patch(
        "app.storage.supabase_storage.settings",
        SimpleNamespace(
            SUPABASE_S3_ENDPOINT="",
            SUPABASE_S3_ACCESS_KEY_ID="key-id",
            SUPABASE_S3_SECRET_ACCESS_KEY="secret",
            SUPABASE_S3_REGION="ap-northeast-1",
        ),
    ):
        assert svc.is_configured() is False


@pytest.mark.anyio
async def test_upload_bytes_returns_public_url_when_base_given():
    svc = SupabaseStorageService()
    mock_client = MagicMock()

    with (
        patch(
            "app.storage.supabase_storage.settings",
            SimpleNamespace(
                SUPABASE_S3_ENDPOINT="https://example.supabase.co/storage/v1/s3",
                SUPABASE_S3_ACCESS_KEY_ID="key-id",
                SUPABASE_S3_SECRET_ACCESS_KEY="secret",
                SUPABASE_S3_REGION="ap-northeast-1",
            ),
        ),
        patch("app.storage.supabase_storage.boto3.client", return_value=mock_client),
    ):
        key, url = await svc.upload_bytes(
            bucket="feedback-attachments",
            object_key="tickets/RT-0001/shot.png",
            data=b"png-bytes",
            content_type="image/png",
            public_base_url="https://cdn.example.com/public/feedback-attachments/",
        )

    assert key == "tickets/RT-0001/shot.png"
    assert url == "https://cdn.example.com/public/feedback-attachments/tickets/RT-0001/shot.png"
    mock_client.put_object.assert_called_once_with(
        Bucket="feedback-attachments",
        Key="tickets/RT-0001/shot.png",
        Body=b"png-bytes",
        ContentType="image/png",
    )


@pytest.mark.anyio
async def test_upload_bytes_falls_back_to_presigned_url():
    svc = SupabaseStorageService()
    mock_client = MagicMock()
    mock_client.generate_presigned_url.return_value = "https://signed.example.com/obj"

    with (
        patch(
            "app.storage.supabase_storage.settings",
            SimpleNamespace(
                SUPABASE_S3_ENDPOINT="https://example.supabase.co/storage/v1/s3",
                SUPABASE_S3_ACCESS_KEY_ID="key-id",
                SUPABASE_S3_SECRET_ACCESS_KEY="secret",
                SUPABASE_S3_REGION="ap-northeast-1",
            ),
        ),
        patch("app.storage.supabase_storage.boto3.client", return_value=mock_client),
    ):
        key, url = await svc.upload_bytes(
            bucket="feedback-attachments",
            object_key="tickets/RT-0001/shot.png",
            data=b"png-bytes",
        )

    assert key == "tickets/RT-0001/shot.png"
    assert url == "https://signed.example.com/obj"
    mock_client.generate_presigned_url.assert_called_once()


@pytest.mark.anyio
async def test_delete_object_and_presigned_url():
    svc = SupabaseStorageService()
    mock_client = MagicMock()
    mock_client.generate_presigned_url.return_value = "https://signed.example.com/dl"

    with (
        patch(
            "app.storage.supabase_storage.settings",
            SimpleNamespace(
                SUPABASE_S3_ENDPOINT="https://example.supabase.co/storage/v1/s3",
                SUPABASE_S3_ACCESS_KEY_ID="key-id",
                SUPABASE_S3_SECRET_ACCESS_KEY="secret",
                SUPABASE_S3_REGION="ap-northeast-1",
            ),
        ),
        patch("app.storage.supabase_storage.boto3.client", return_value=mock_client),
    ):
        await svc.delete_object(bucket="feedback-attachments", object_key="tickets/RT-0001/a.png")
        dl_url = await svc.get_presigned_url(
            bucket="feedback-attachments", object_key="tickets/RT-0001/a.png", expires_in=600
        )

    mock_client.delete_object.assert_called_once_with(
        Bucket="feedback-attachments",
        Key="tickets/RT-0001/a.png",
    )
    assert dl_url == "https://signed.example.com/dl"


@pytest.mark.anyio
async def test_upload_bytes_raises_when_unconfigured():
    svc = SupabaseStorageService()
    with patch(
        "app.storage.supabase_storage.settings",
        SimpleNamespace(
            SUPABASE_S3_ENDPOINT="",
            SUPABASE_S3_ACCESS_KEY_ID="",
            SUPABASE_S3_SECRET_ACCESS_KEY="",
            SUPABASE_S3_REGION="ap-northeast-1",
        ),
    ):
        with pytest.raises(ValueError, match="Supabase S3 credentials"):
            await svc.upload_bytes(
                bucket="feedback-attachments",
                object_key="a.png",
                data=b"123",
            )
