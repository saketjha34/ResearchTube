"""Unit tests for app.utils.security_utils."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
import pytest

from app.core.config import settings
from app.utils.security_utils import (
    create_access_token,
    create_refresh_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)


def test_hash_and_verify_password():
    hashed = hash_password("s3cr3t-password")
    assert hashed != "s3cr3t-password"
    assert verify_password("s3cr3t-password", hashed) is True
    assert verify_password("wrong-password", hashed) is False


def test_create_and_decode_access_token():
    user_id = uuid4()
    token = create_access_token(user_id)
    payload = decode_access_token(token)
    assert payload["sub"] == str(user_id)
    assert payload["type"] == "access"
    assert "exp" in payload


def test_decode_access_token_invalid_and_expired():
    expired_token = jwt.encode(
        {
            "sub": str(uuid4()),
            "type": "access",
            "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(expired_token)

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token("not.a.valid.jwt")


def test_create_and_hash_refresh_token():
    token1 = create_refresh_token()
    token2 = create_refresh_token()
    assert isinstance(token1, str) and len(token1) > 0
    assert token1 != token2

    digest1 = hash_refresh_token(token1)
    digest2 = hash_refresh_token(token1)
    assert digest1 == digest2
    assert len(digest1) == 64
