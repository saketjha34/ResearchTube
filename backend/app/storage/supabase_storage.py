"""
SupabaseStorageService — Generic S3-compatible object storage client for Supabase Storage.
"""

from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import Optional

import boto3
from botocore.config import Config
import structlog

from app.core.config import settings

_logger = structlog.get_logger("supabase_storage")

_FILENAME_SAFE_RE = re.compile(r"[^A-Za-z0-9._-]+")


class SupabaseStorageService:
    """Generic singleton S3 client wrapper for Supabase Storage buckets."""

    _instance: "SupabaseStorageService | None" = None

    def __new__(cls) -> "SupabaseStorageService":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def is_configured(self) -> bool:
        return bool(
            settings.SUPABASE_S3_ENDPOINT
            and settings.SUPABASE_S3_ACCESS_KEY_ID
            and settings.SUPABASE_S3_SECRET_ACCESS_KEY
        )

    def _build_client(self):
        if not self.is_configured():
            raise ValueError(
                "Supabase S3 credentials (SUPABASE_S3_ENDPOINT, SUPABASE_S3_ACCESS_KEY_ID, "
                "SUPABASE_S3_SECRET_ACCESS_KEY) must be configured."
            )
        return boto3.client(
            "s3",
            endpoint_url=settings.SUPABASE_S3_ENDPOINT,
            region_name=settings.SUPABASE_S3_REGION,
            aws_access_key_id=settings.SUPABASE_S3_ACCESS_KEY_ID,
            aws_secret_access_key=settings.SUPABASE_S3_SECRET_ACCESS_KEY,
            config=Config(s3={"addressing_style": "path"}),
        )

    @staticmethod
    def sanitize_filename(filename: str) -> str:
        """Sanitize an arbitrary filename for safe use in object keys."""
        base = Path(filename or "file").name
        cleaned = _FILENAME_SAFE_RE.sub("_", base).strip("._")
        return (cleaned or "file")[:120]

    def _upload_sync(
        self,
        bucket: str,
        object_key: str,
        data: bytes,
        content_type: str,
        public_base_url: Optional[str],
        presign_expires_in: int,
    ) -> str:
        client = self._build_client()
        client.put_object(
            Bucket=bucket,
            Key=object_key,
            Body=data,
            ContentType=content_type,
        )

        if public_base_url:
            base = public_base_url.rstrip("/")
            return f"{base}/{object_key}"

        return client.generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket, "Key": object_key},
            ExpiresIn=presign_expires_in,
        )

    async def upload_bytes(
        self,
        *,
        bucket: str,
        object_key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
        public_base_url: Optional[str] = None,
        presign_expires_in: int = 604800,
    ) -> tuple[str, str]:
        """Upload raw bytes to any Supabase bucket and return `(object_key, access_url)`."""
        access_url = await asyncio.to_thread(
            self._upload_sync,
            bucket,
            object_key,
            data,
            content_type,
            public_base_url,
            presign_expires_in,
        )
        _logger.info(
            "storage.object_uploaded",
            bucket=bucket,
            object_key=object_key,
            size_bytes=len(data),
        )
        return object_key, access_url

    def _delete_sync(self, bucket: str, object_key: str) -> None:
        client = self._build_client()
        client.delete_object(Bucket=bucket, Key=object_key)

    async def delete_object(self, *, bucket: str, object_key: str) -> None:
        """Delete an object from any Supabase bucket."""
        await asyncio.to_thread(self._delete_sync, bucket, object_key)
        _logger.info("storage.object_deleted", bucket=bucket, object_key=object_key)

    def _presign_sync(self, bucket: str, object_key: str, expires_in: int) -> str:
        client = self._build_client()
        return client.generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket, "Key": object_key},
            ExpiresIn=expires_in,
        )

    async def get_presigned_url(
        self,
        *,
        bucket: str,
        object_key: str,
        expires_in: int = 3600,
    ) -> str:
        """Generate a temporary presigned download URL for an object."""
        return await asyncio.to_thread(self._presign_sync, bucket, object_key, expires_in)


supabase_storage = SupabaseStorageService()
