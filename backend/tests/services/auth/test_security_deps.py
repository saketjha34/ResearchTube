"""Unit tests for app.services.auth.security_deps."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import jwt
import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.services.auth.security_deps import get_current_user, get_optional_user
from app.utils.security_utils import create_access_token


def _encode_custom_token(payload: dict) -> str:
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


@pytest.mark.anyio
async def test_get_current_user_success(mock_async_session):
    user_id = uuid4()
    user = SimpleNamespace(id=user_id, is_active=True)
    mock_async_session.scalar.return_value = user
    token = create_access_token(user_id)

    result = await get_current_user(token=token, db=mock_async_session)
    assert result is user


@pytest.mark.anyio
async def test_get_current_user_token_validation_errors(mock_async_session):
    expired = _encode_custom_token(
        {
            "sub": str(uuid4()),
            "type": "access",
            "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
        }
    )
    with pytest.raises(HTTPException) as exc:
        await get_current_user(token=expired, db=mock_async_session)
    assert exc.value.status_code == 401
    assert exc.value.detail == "Token has expired."

    with pytest.raises(HTTPException) as exc:
        await get_current_user(token="invalid.jwt.token", db=mock_async_session)
    assert exc.value.status_code == 401
    assert exc.value.detail == "Invalid authentication token."

    wrong_type = _encode_custom_token(
        {
            "sub": str(uuid4()),
            "type": "refresh",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
        }
    )
    with pytest.raises(HTTPException) as exc:
        await get_current_user(token=wrong_type, db=mock_async_session)
    assert exc.value.status_code == 401
    assert exc.value.detail == "Invalid access token."

    no_sub = _encode_custom_token(
        {"type": "access", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)}
    )
    with pytest.raises(HTTPException) as exc:
        await get_current_user(token=no_sub, db=mock_async_session)
    assert exc.value.status_code == 401
    assert exc.value.detail == "Invalid token payload."

    bad_uuid = _encode_custom_token(
        {
            "sub": "not-a-uuid",
            "type": "access",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
        }
    )
    with pytest.raises(HTTPException) as exc:
        await get_current_user(token=bad_uuid, db=mock_async_session)
    assert exc.value.status_code == 401
    assert exc.value.detail == "Invalid user ID."


@pytest.mark.anyio
async def test_get_current_user_db_state_errors(mock_async_session):
    token = create_access_token(uuid4())

    mock_async_session.scalar.return_value = None
    with pytest.raises(HTTPException) as exc:
        await get_current_user(token=token, db=mock_async_session)
    assert exc.value.status_code == 401
    assert exc.value.detail == "User not found."

    mock_async_session.scalar.return_value = SimpleNamespace(id=uuid4(), is_active=False)
    with pytest.raises(HTTPException) as exc:
        await get_current_user(token=token, db=mock_async_session)
    assert exc.value.status_code == 403
    assert exc.value.detail == "User account is inactive."


@pytest.mark.anyio
async def test_get_optional_user_cases(mock_async_session):
    assert await get_optional_user(token=None, db=mock_async_session) is None
    assert await get_optional_user(token="bad.token", db=mock_async_session) is None

    wrong_type = _encode_custom_token(
        {
            "sub": str(uuid4()),
            "type": "refresh",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
        }
    )
    assert await get_optional_user(token=wrong_type, db=mock_async_session) is None

    user_id = uuid4()
    token = create_access_token(user_id)
    active_user = SimpleNamespace(id=user_id, is_active=True)
    mock_async_session.scalar.return_value = active_user
    assert await get_optional_user(token=token, db=mock_async_session) is active_user

    mock_async_session.scalar.return_value = SimpleNamespace(id=user_id, is_active=False)
    assert await get_optional_user(token=token, db=mock_async_session) is None
