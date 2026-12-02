"""Unit tests for app.services.auth.profile_service."""

from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.services.auth.profile_service import profile_service
from app.utils.security_utils import hash_password, verify_password


@pytest.mark.anyio
async def test_get_user_by_id(mock_async_session):
    user = SimpleNamespace(id=uuid4())
    mock_async_session.scalar.return_value = user

    assert await profile_service.get_user_by_id(mock_async_session, user.id) is user
    mock_async_session.scalar.return_value = None
    assert await profile_service.get_user_by_id(mock_async_session, uuid4()) is None


@pytest.mark.anyio
async def test_update_user_profile_success_and_duplicate_username(mock_async_session):
    mock_async_session.refresh = AsyncMock()
    user = SimpleNamespace(id=uuid4(), full_name="Old Name", username="oldname")

    mock_async_session.scalar.return_value = None
    updated = await profile_service.update_user_profile(
        mock_async_session, user, full_name="  New Name  ", username="  newname  "
    )
    assert updated.full_name == "New Name"
    assert updated.username == "newname"
    mock_async_session.commit.assert_awaited_once()
    mock_async_session.refresh.assert_awaited_once_with(user)

    # Blank strings normalize to None without DB uniqueness query
    mock_async_session.scalar.reset_mock()
    await profile_service.update_user_profile(mock_async_session, user, full_name="   ", username="   ")
    assert user.full_name is None
    assert user.username is None
    mock_async_session.scalar.assert_not_awaited()

    # Taken username raises ValueError
    mock_async_session.scalar.return_value = SimpleNamespace(id=uuid4())
    with pytest.raises(ValueError, match="already taken"):
        await profile_service.update_user_profile(
            mock_async_session, user, full_name=None, username="taken"
        )


@pytest.mark.anyio
async def test_change_password_cases(mock_async_session):
    user = SimpleNamespace(id=uuid4())

    mock_async_session.scalar.return_value = None
    with pytest.raises(ValueError, match="not available"):
        await profile_service.change_password(mock_async_session, user, "old", "newpass123")

    auth = SimpleNamespace(password_hash=hash_password("current-pass"), last_password_change=None)
    mock_async_session.scalar.return_value = auth
    with pytest.raises(ValueError, match="incorrect"):
        await profile_service.change_password(mock_async_session, user, "wrong-pass", "newpass123")

    await profile_service.change_password(mock_async_session, user, "current-pass", "newpass123")
    assert verify_password("newpass123", auth.password_hash) is True
    assert auth.last_password_change is not None
    mock_async_session.commit.assert_awaited_once()
