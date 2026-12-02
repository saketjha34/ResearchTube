"""Unit tests for app.services.auth.local_auth_service."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from app.db.models import RefreshToken, User, UserAuth
from app.services.auth.local_auth_service import local_auth_service
from app.utils.security_utils import decode_access_token, hash_password, hash_refresh_token, verify_password


@pytest.mark.anyio
async def test_create_local_user_success(mock_async_session):
    mock_async_session.refresh = AsyncMock()
    mock_async_session.scalar.side_effect = [None, None]

    added = []
    mock_async_session.add.side_effect = lambda obj: added.append(obj)

    user = await local_auth_service.create_local_user(
        mock_async_session,
        email="  Alice@Example.com ",
        password="strong-password",
        username=" alice ",
        full_name=" Alice Smith ",
    )

    assert isinstance(user, User)
    assert user.email == "alice@example.com"
    assert user.username == "alice"
    assert user.full_name == "Alice Smith"
    assert len(added) == 2
    assert isinstance(added[1], UserAuth)
    assert verify_password("strong-password", added[1].password_hash) is True
    mock_async_session.flush.assert_awaited_once()
    mock_async_session.commit.assert_awaited_once()
    mock_async_session.refresh.assert_awaited_once_with(user)


@pytest.mark.anyio
async def test_create_local_user_duplicate_prechecks_and_integrity_error(mock_async_session):
    mock_async_session.scalar.return_value = SimpleNamespace(id=uuid4())
    with pytest.raises(ValueError, match="email already exists"):
        await local_auth_service.create_local_user(mock_async_session, "dup@example.com", "password123")

    mock_async_session.scalar.side_effect = [None, SimpleNamespace(id=uuid4())]
    with pytest.raises(ValueError, match="username already exists"):
        await local_auth_service.create_local_user(
            mock_async_session, "new@example.com", "password123", username="dupuser"
        )

    for orig_msg, expected in [
        ("duplicate key value violates unique constraint users_username_key", "username already exists"),
        ("duplicate key value violates unique constraint users_email_key", "email already exists"),
        ("some other db constraint", "conflicting account details"),
    ]:
        mock_async_session.scalar.side_effect = [None, None]
        mock_async_session.commit.side_effect = IntegrityError("stmt", {}, Exception(orig_msg))
        with pytest.raises(ValueError, match=expected):
            await local_auth_service.create_local_user(
                mock_async_session, "race@example.com", "password123", username="race"
            )
        mock_async_session.rollback.assert_awaited()


@pytest.mark.anyio
async def test_authenticate_user_cases(mock_async_session):
    hashed = hash_password("correct-pass")
    active_user = SimpleNamespace(
        id=uuid4(),
        is_active=True,
        auth=SimpleNamespace(password_hash=hashed),
    )

    mock_async_session.scalar.return_value = active_user
    assert await local_auth_service.authenticate_user(mock_async_session, "User@Example.com", "correct-pass") is active_user
    assert await local_auth_service.authenticate_user(mock_async_session, "User@Example.com", "wrong-pass") is None

    mock_async_session.scalar.return_value = SimpleNamespace(id=uuid4(), is_active=False, auth=SimpleNamespace(password_hash=hashed))
    assert await local_auth_service.authenticate_user(mock_async_session, "u@example.com", "correct-pass") is None

    mock_async_session.scalar.return_value = SimpleNamespace(id=uuid4(), is_active=True, auth=None)
    assert await local_auth_service.authenticate_user(mock_async_session, "u@example.com", "correct-pass") is None

    mock_async_session.scalar.return_value = None
    assert await local_auth_service.authenticate_user(mock_async_session, "missing@example.com", "correct-pass") is None


@pytest.mark.anyio
async def test_create_and_get_refresh_session(mock_async_session):
    user = SimpleNamespace(id=uuid4())
    raw_token = await local_auth_service.create_refresh_session(mock_async_session, user)

    assert isinstance(raw_token, str) and len(raw_token) > 0
    stored = mock_async_session.add.call_args[0][0]
    assert isinstance(stored, RefreshToken)
    assert stored.token_hash == hash_refresh_token(raw_token)
    assert stored.revoked is False
    mock_async_session.commit.assert_awaited_once()

    now = datetime.now(timezone.utc)
    mock_async_session.scalar.return_value = None
    assert await local_auth_service.get_refresh_session(mock_async_session, "missing") is None

    valid_session = SimpleNamespace(revoked=False, expires_at=now + timedelta(days=1))
    mock_async_session.scalar.return_value = valid_session
    assert await local_auth_service.get_refresh_session(mock_async_session, raw_token) is valid_session

    expired_session = SimpleNamespace(revoked=False, expires_at=now - timedelta(minutes=1))
    mock_async_session.scalar.return_value = expired_session
    assert await local_auth_service.get_refresh_session(mock_async_session, raw_token) is None

    grace_session = SimpleNamespace(
        revoked=True, revoked_at=now - timedelta(seconds=5), expires_at=now + timedelta(days=1)
    )
    mock_async_session.scalar.return_value = grace_session
    assert await local_auth_service.get_refresh_session(mock_async_session, raw_token) is grace_session

    stale_revoked = SimpleNamespace(
        revoked=True, revoked_at=now - timedelta(seconds=120), expires_at=now + timedelta(days=1)
    )
    mock_async_session.scalar.return_value = stale_revoked
    assert await local_auth_service.get_refresh_session(mock_async_session, raw_token) is None


@pytest.mark.anyio
async def test_create_token_pair(mock_async_session):
    user = SimpleNamespace(id=uuid4())
    access_token, refresh_token = await local_auth_service.create_token_pair(mock_async_session, user)

    payload = decode_access_token(access_token)
    assert payload["sub"] == str(user.id)
    assert payload["type"] == "access"
    assert isinstance(refresh_token, str) and len(refresh_token) > 0


@pytest.mark.anyio
async def test_rotate_refresh_token_standard_and_grace_window(mock_async_session):
    now = datetime.now(timezone.utc)
    user = SimpleNamespace(id=uuid4(), is_active=True)

    active_session = SimpleNamespace(
        user_id=user.id,
        expires_at=now + timedelta(days=2),
        revoked=False,
        revoked_at=None,
        replaced_by_hash=None,
    )
    mock_async_session.scalar.side_effect = [active_session, user]

    new_access, new_refresh = await local_auth_service.rotate_refresh_token(mock_async_session, "old-raw")
    assert decode_access_token(new_access)["sub"] == str(user.id)
    assert new_refresh != "old-raw"
    assert active_session.revoked is True
    assert active_session.replaced_by_hash == hash_refresh_token(new_refresh)
    mock_async_session.add.assert_called_once()
    mock_async_session.commit.assert_awaited_once()

    # Grace window hit returns new access token with same raw refresh token
    grace_session = SimpleNamespace(
        user_id=user.id,
        expires_at=now + timedelta(days=2),
        revoked=True,
        revoked_at=now - timedelta(seconds=5),
        replaced_by_hash="already-rotated-hash",
    )
    mock_async_session.scalar.side_effect = [grace_session, user]
    mock_async_session.commit.reset_mock()

    grace_access, returned_raw = await local_auth_service.rotate_refresh_token(mock_async_session, "old-raw")
    assert decode_access_token(grace_access)["sub"] == str(user.id)
    assert returned_raw == "old-raw"
    mock_async_session.commit.assert_not_awaited()


@pytest.mark.anyio
async def test_rotate_refresh_token_errors(mock_async_session):
    now = datetime.now(timezone.utc)

    mock_async_session.scalar.return_value = None
    with pytest.raises(ValueError, match="Invalid refresh token"):
        await local_auth_service.rotate_refresh_token(mock_async_session, "missing")

    mock_async_session.scalar.return_value = SimpleNamespace(
        user_id=uuid4(), expires_at=now - timedelta(minutes=1), revoked=False
    )
    with pytest.raises(ValueError, match="Session expired"):
        await local_auth_service.rotate_refresh_token(mock_async_session, "expired")

    active_session = SimpleNamespace(
        user_id=uuid4(), expires_at=now + timedelta(days=1), revoked=False
    )
    mock_async_session.scalar.side_effect = [active_session, SimpleNamespace(id=active_session.user_id, is_active=False)]
    with pytest.raises(ValueError, match="inactive"):
        await local_auth_service.rotate_refresh_token(mock_async_session, "inactive-user")

    revoked_session = SimpleNamespace(
        user_id=uuid4(),
        expires_at=now + timedelta(days=1),
        revoked=True,
        revoked_at=now - timedelta(seconds=120),
        replaced_by_hash="hash",
    )
    mock_async_session.scalar.side_effect = [revoked_session, SimpleNamespace(id=revoked_session.user_id, is_active=True)]
    with pytest.raises(ValueError, match="Invalid or expired refresh token"):
        await local_auth_service.rotate_refresh_token(mock_async_session, "stale-revoked")


@pytest.mark.anyio
async def test_revoke_refresh_token(mock_async_session):
    session = SimpleNamespace(revoked=False, revoked_at=None)
    mock_async_session.scalar.return_value = session

    await local_auth_service.revoke_refresh_token(mock_async_session, "raw-tok")
    assert session.revoked is True
    assert session.revoked_at is not None
    mock_async_session.commit.assert_awaited_once()

    mock_async_session.commit.reset_mock()
    mock_async_session.scalar.return_value = None
    await local_auth_service.revoke_refresh_token(mock_async_session, "missing")
    mock_async_session.commit.assert_not_awaited()
