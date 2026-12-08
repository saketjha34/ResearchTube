"""
SupabaseStorageService — Lightweight S3-compatible object storage client for Supabase Storage
using pure-Python AWS Signature V4 + httpx (avoids 23MB boto3/botocore bundle overhead).
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import hashlib
import hmac
from pathlib import Path
import re
from typing import Optional
from urllib.parse import quote, urlparse

import httpx
import structlog

from app.core.config import settings

_logger = structlog.get_logger("supabase_storage")

_FILENAME_SAFE_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _sign(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _signing_key(secret_key: str, date_stamp: str, region: str, service: str = "s3") -> bytes:
    k_date = _sign(("AWS4" + secret_key).encode("utf-8"), date_stamp)
    k_region = _sign(k_date, region)
    k_service = _sign(k_region, service)
    return _sign(k_service, "aws4_request")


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

    def _validate_configured(self) -> tuple[str, str, str, str]:
        if not self.is_configured():
            raise ValueError(
                "Supabase S3 credentials (SUPABASE_S3_ENDPOINT, SUPABASE_S3_ACCESS_KEY_ID, "
                "SUPABASE_S3_SECRET_ACCESS_KEY) must be configured."
            )
        return (
            settings.SUPABASE_S3_ENDPOINT.rstrip("/"),
            settings.SUPABASE_S3_REGION or "us-east-1",
            settings.SUPABASE_S3_ACCESS_KEY_ID,
            settings.SUPABASE_S3_SECRET_ACCESS_KEY,
        )

    @staticmethod
    def sanitize_filename(filename: str) -> str:
        """Sanitize an arbitrary filename for safe use in object keys."""
        base = Path(filename or "file").name
        cleaned = _FILENAME_SAFE_RE.sub("_", base).strip("._")
        return (cleaned or "file")[:120]

    @staticmethod
    def _object_url(endpoint: str, bucket: str, object_key: str) -> tuple[str, str, str]:
        parsed = urlparse(endpoint)
        base_path = parsed.path.rstrip("/")
        encoded_key = quote(object_key.lstrip("/"), safe="/-_.~")
        canonical_uri = f"{base_path}/{bucket}/{encoded_key}"
        full_url = f"{parsed.scheme}://{parsed.netloc}{canonical_uri}"
        return parsed.netloc, canonical_uri, full_url

    def _signed_headers(
        self,
        *,
        method: str,
        endpoint: str,
        region: str,
        access_key: str,
        secret_key: str,
        bucket: str,
        object_key: str,
        payload: bytes,
        content_type: Optional[str] = None,
    ) -> tuple[str, dict[str, str]]:
        host, canonical_uri, full_url = self._object_url(endpoint, bucket, object_key)
        now = datetime.now(timezone.utc)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = now.strftime("%Y%m%d")
        payload_hash = hashlib.sha256(payload).hexdigest()

        headers_map = {
            "host": host,
            "x-amz-content-sha256": payload_hash,
            "x-amz-date": amz_date,
        }
        if content_type:
            headers_map["content-type"] = content_type

        sorted_keys = sorted(headers_map.keys())
        canonical_headers = "".join(f"{k}:{headers_map[k]}\n" for k in sorted_keys)
        signed_headers = ";".join(sorted_keys)

        canonical_request = "\n".join(
            [
                method,
                canonical_uri,
                "",
                canonical_headers,
                signed_headers,
                payload_hash,
            ]
        )
        scope = f"{date_stamp}/{region}/s3/aws4_request"
        string_to_sign = "\n".join(
            [
                "AWS4-HMAC-SHA256",
                amz_date,
                scope,
                hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
            ]
        )
        sig_key = _signing_key(secret_key, date_stamp, region)
        signature = hmac.new(sig_key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

        headers_map["Authorization"] = (
            f"AWS4-HMAC-SHA256 Credential={access_key}/{scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        )
        return full_url, headers_map

    def _presign_sync(self, bucket: str, object_key: str, expires_in: int) -> str:
        endpoint, region, access_key, secret_key = self._validate_configured()
        host, canonical_uri, full_url = self._object_url(endpoint, bucket, object_key)
        now = datetime.now(timezone.utc)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = now.strftime("%Y%m%d")
        scope = f"{date_stamp}/{region}/s3/aws4_request"

        query_params = {
            "X-Amz-Algorithm": "AWS4-HMAC-SHA256",
            "X-Amz-Credential": quote(f"{access_key}/{scope}", safe=""),
            "X-Amz-Date": amz_date,
            "X-Amz-Expires": str(expires_in),
            "X-Amz-SignedHeaders": "host",
        }
        canonical_query = "&".join(f"{k}={query_params[k]}" for k in sorted(query_params.keys()))
        canonical_headers = f"host:{host}\n"
        canonical_request = "\n".join(
            [
                "GET",
                canonical_uri,
                canonical_query,
                canonical_headers,
                "host",
                "UNSIGNED-PAYLOAD",
            ]
        )
        string_to_sign = "\n".join(
            [
                "AWS4-HMAC-SHA256",
                amz_date,
                scope,
                hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
            ]
        )
        sig_key = _signing_key(secret_key, date_stamp, region)
        signature = hmac.new(sig_key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
        return f"{full_url}?{canonical_query}&X-Amz-Signature={signature}"

    def _upload_sync(
        self,
        bucket: str,
        object_key: str,
        data: bytes,
        content_type: str,
        public_base_url: Optional[str],
        presign_expires_in: int,
    ) -> str:
        endpoint, region, access_key, secret_key = self._validate_configured()
        url, headers = self._signed_headers(
            method="PUT",
            endpoint=endpoint,
            region=region,
            access_key=access_key,
            secret_key=secret_key,
            bucket=bucket,
            object_key=object_key,
            payload=data,
            content_type=content_type,
        )
        with httpx.Client(timeout=30.0) as client:
            resp = client.put(url, content=data, headers=headers)
            resp.raise_for_status()

        if public_base_url:
            base = public_base_url.rstrip("/")
            return f"{base}/{object_key}"

        return self._presign_sync(bucket, object_key, presign_expires_in)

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
        endpoint, region, access_key, secret_key = self._validate_configured()
        url, headers = self._signed_headers(
            method="DELETE",
            endpoint=endpoint,
            region=region,
            access_key=access_key,
            secret_key=secret_key,
            bucket=bucket,
            object_key=object_key,
            payload=b"",
        )
        with httpx.Client(timeout=30.0) as client:
            resp = client.delete(url, headers=headers)
            resp.raise_for_status()

    async def delete_object(self, *, bucket: str, object_key: str) -> None:
        """Delete an object from any Supabase bucket."""
        await asyncio.to_thread(self._delete_sync, bucket, object_key)
        _logger.info("storage.object_deleted", bucket=bucket, object_key=object_key)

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
