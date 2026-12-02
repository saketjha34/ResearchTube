"""Unit tests for app.services.auth.forget_password."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.db.models import PasswordResetToken, UserAuth
from app.services.auth.forget_password import ForgetPasswordService, forget_password_service
from app.utils.security_utils import verify_password


def test_hash_token_and_mask_email():
    svc = ForgetPasswordService()
    assert svc._hash_token("  my-token  ") == svc._hash_token("my-token")
    assert len(svc._hash_token("my-token")) == 64

    assert svc._mask_email("ab@example.com") == "a***@example.com"
    assert svc._mask_email("saket@example.com") == "s***t@example.com"
    assert svc._mask_email("no-at-symbol") == "no-at-symbol"


@pytest.mark.anyio
async def test_request_password_reset_skips_blank_missing_or_inactive(mock_async_session):
    with patch(
        "app.services.auth.forget_password.email_service.send_password_reset_email",
        new_callable=AsyncMock,
    ) as mock_send:
        await forget_password_service.request_password_reset(mock_async_session, "   ")
        mock_async_session.scalar.assert_not_awaited()

        mock_async_session.scalar.return_value = None
        await forget_password_service.request_password_reset(mock_async_session, "missing@example.com")

        mock_async_session.scalar.return_value = SimpleNamespace(
            id=uuid4(), email="inactive@example.com", is_active=False
        )
        await forget_password_service.request_password_reset(mock_async_session, "inactive@example.com")

        mock_async_session.add.assert_not_called()
        mock_send.assert_not_awaited()


@pytest.mark.anyio
async def test_request_password_reset_creates_token_and_sends_email(mock_async_session):
    user = SimpleNamespace(
        id=uuid4(),
        email="user@example.com",
        username="testuser",
        full_name="Test User",
        is_active=True,
    )
    mock_async_session.scalar.return_value = user

    with patch(
        "app.services.auth.forget_password.email_service.send_password_reset_email",
        new_callable=AsyncMock,
    ) as mock_send:
        await forget_password_service.request_password_reset(mock_async_session, "User@Example.com")

    mock_async_session.execute.assert_awaited_once()
    mock_async_session.add.assert_called_once()
    added_record = mock_async_session.add.call_args[0][0]
    assert isinstance(added_record, PasswordResetToken)
    assert added_record.user_id == user.id
    assert added_record.used is False
    mock_async_session.commit.assert_awaited_once()

    mock_send.assert_awaited_once()
    kwargs = mock_send.call_args.kwargs
    assert kwargs["to_email"] == "user@example.com"
    assert kwargs["username"] == "testuser"
    assert "/reset-password?token=" in kwargs["reset_url"]


@pytest.mark.anyio
async def test_verify_reset_token_success_and_errors(mock_async_session):
    mock_async_session.scalar.return_value = None
    with pytest.raises(ValueError, match="invalid"):
        await forget_password_service.verify_reset_token(mock_async_session, "bad-token")

    mock_async_session.scalar.return_value = SimpleNamespace(
        used=True,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        user=SimpleNamespace(email="saket@example.com"),
    )
    with pytest.raises(ValueError, match="already been used"):
        await forget_password_service.verify_reset_token(mock_async_session, "used-token")

    mock_async_session.scalar.return_value = SimpleNamespace(
        used=False,
        expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        user=SimpleNamespace(email="saket@example.com"),
    )
    with pytest.raises(ValueError, match="expired"):
        await forget_password_service.verify_reset_token(mock_async_session, "expired-token")

    mock_async_session.scalar.return_value = SimpleNamespace(
        used=False,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        user=SimpleNamespace(email="saket@example.com"),
    )
    res = await forget_password_service.verify_reset_token(mock_async_session, "good-token")
    assert res == {"valid": True, "email_masked": "s***t@example.com"}


@pytest.mark.anyio
async def test_reset_password_validation_errors(mock_async_session):
    with pytest.raises(ValueError, match="do not match"):
        await forget_password_service.reset_password(
            mock_async_session, "tok", "u@example.com", "password123", "different123"
        )

    with pytest.raises(ValueError, match="at least 8 characters"):
        await forget_password_service.reset_password(
            mock_async_session, "tok", "u@example.com", "short", "short"
        )

    mock_async_session.scalar.return_value = None
    with pytest.raises(ValueError, match="invalid or has expired"):
        await forget_password_service.reset_password(
            mock_async_session, "tok", "u@example.com", "password123", "password123"
        )

    mock_async_session.scalar.return_value = SimpleNamespace(
        used=False,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        user=SimpleNamespace(
            id=uuid4(), email="owner@example.com", username="owner", is_active=False, auth=None
        ),
    )
    with pytest.raises(ValueError, match="inactive or not found"):
        await forget_password_service.reset_password(
            mock_async_session, "tok", "owner@example.com", "password123", "password123"
        )

    mock_async_session.scalar.return_value = SimpleNamespace(
        used=False,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        user=SimpleNamespace(
            id=uuid4(), email="owner@example.com", username="owner", is_active=True, auth=None
        ),
    )
    with pytest.raises(ValueError, match="does not match the account"):
        await forget_password_service.reset_password(
            mock_async_session, "tok", "wrong@example.com", "password123", "password123"
        )


@pytest.mark.anyio
async def test_reset_password_updates_existing_auth_and_revokes_tokens(mock_async_session):
    auth = SimpleNamespace(password_hash="old-hash", last_password_change=None)
    user = SimpleNamespace(
        id=uuid4(),
        email="owner@example.com",
        username="owner",
        is_active=True,
        auth=auth,
    )
    token_record = SimpleNamespace(
        used=False,
        used_at=None,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        user=user,
    )
    mock_async_session.scalar.return_value = token_record

    await forget_password_service.reset_password(
        mock_async_session, "tok", "OWNER", "new-secure-pass", "new-secure-pass"
    )

    assert verify_password("new-secure-pass", auth.password_hash) is True
    assert auth.last_password_change is not None
    assert token_record.used is True
    assert token_record.used_at is not None
    mock_async_session.execute.assert_awaited_once()
    mock_async_session.commit.assert_awaited_once()


@pytest.mark.anyio
async def test_reset_password_creates_auth_when_missing(mock_async_session):
    user = SimpleNamespace(
        id=uuid4(),
        email="oauth@example.com",
        username=None,
        is_active=True,
        auth=None,
    )
    token_record = SimpleNamespace(
        used=False,
        used_at=None,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        user=user,
    )
    mock_async_session.scalar.return_value = token_record

    await forget_password_service.reset_password(
        mock_async_session, "tok", "oauth@example.com", "new-secure-pass", "new-secure-pass"
    )

    mock_async_session.add.assert_called_once()
    created_auth = mock_async_session.add.call_args[0][0]
    assert isinstance(created_auth, UserAuth)
    assert created_auth.user_id == user.id
    assert verify_password("new-secure-pass", created_auth.password_hash) is True
    assert token_record.used is True
    mock_async_session.commit.assert_awaited_once()
