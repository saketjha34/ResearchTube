"""Unit tests for app.services.auth.google_auth_service."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import unquote
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.responses import RedirectResponse

from app.db.models import OAuthAccount, User
from app.services.auth.google_auth_service import google_auth_service


def _make_request(forwarded_proto: str | None = None) -> MagicMock:
    req = MagicMock()
    req.scope = {"scheme": "http"}
    req.headers = {"x-forwarded-proto": forwarded_proto} if forwarded_proto else {}
    req.url_for.return_value = "https://api.example.com/auth/google/callback"
    return req


@pytest.mark.anyio
async def test_get_authorization_redirect_sets_https_and_prompt():
    req = _make_request(forwarded_proto="https")
    mock_redirect = RedirectResponse(url="https://accounts.google.com/o/oauth2/auth")

    with patch.object(
        google_auth_service._oauth.google,
        "authorize_redirect",
        new_callable=AsyncMock,
        return_value=mock_redirect,
    ) as mock_auth_redirect:
        res = await google_auth_service.get_authorization_redirect(req, prompt=None)

    assert res is mock_redirect
    assert req.scope["scheme"] == "https"
    mock_auth_redirect.assert_awaited_once_with(
        req,
        "https://api.example.com/auth/google/callback",
        prompt="select_account",
        access_type="offline",
        include_granted_scopes="true",
    )


@pytest.mark.anyio
async def test_handle_google_callback_token_and_userinfo_errors(mock_async_session):
    req = _make_request()

    with patch.object(
        google_auth_service._oauth.google,
        "authorize_access_token",
        new_callable=AsyncMock,
        side_effect=RuntimeError("oauth boom"),
    ):
        with pytest.raises(HTTPException) as exc:
            await google_auth_service.handle_google_callback(req, mock_async_session)
    assert exc.value.status_code == 401

    with patch.object(
        google_auth_service._oauth.google,
        "authorize_access_token",
        new_callable=AsyncMock,
        return_value={},
    ):
        with pytest.raises(HTTPException) as exc2:
            await google_auth_service.handle_google_callback(req, mock_async_session)
    assert exc2.value.status_code == 401

    with patch.object(
        google_auth_service._oauth.google,
        "authorize_access_token",
        new_callable=AsyncMock,
        return_value={"userinfo": {"sub": "g-123"}},
    ):
        with pytest.raises(HTTPException) as exc3:
            await google_auth_service.handle_google_callback(req, mock_async_session)
    assert exc3.value.status_code == 400


@pytest.mark.anyio
async def test_handle_google_callback_existing_oauth_account(mock_async_session):
    req = _make_request()
    user = SimpleNamespace(
        id=uuid4(),
        email="existing@example.com",
        username="existing",
        full_name="Existing User",
        profile_picture_url="https://img/pic.png",
        is_active=True,
        is_verified=True,
    )
    oauth_account = SimpleNamespace(user_id=user.id)
    mock_async_session.scalar.side_effect = [oauth_account, user]

    token_data = {
        "userinfo": {
            "sub": "google-sub-1",
            "email": "existing@example.com",
            "name": "Existing User",
            "picture": "https://img/pic.png",
            "email_verified": True,
        }
    }

    with (
        patch.object(
            google_auth_service._oauth.google,
            "authorize_access_token",
            new_callable=AsyncMock,
            return_value=token_data,
        ),
        patch(
            "app.services.auth.google_auth_service.local_auth_service.create_token_pair",
            new_callable=AsyncMock,
            return_value=("access-jwt", "refresh-tok"),
        ),
    ):
        resp = await google_auth_service.handle_google_callback(req, mock_async_session)

    assert isinstance(resp, RedirectResponse)
    assert resp.status_code == 302
    location = resp.headers["location"]
    assert "/auth/callback#access_token=access-jwt&refresh_token=refresh-tok" in location
    user_fragment = location.split("&user=")[1]
    parsed_user = json.loads(unquote(user_fragment))
    assert parsed_user["email"] == "existing@example.com"


@pytest.mark.anyio
async def test_handle_google_callback_creates_new_user_and_oauth_account(mock_async_session):
    req = _make_request()
    mock_async_session.refresh = AsyncMock()
    mock_async_session.scalar.side_effect = [None, None]

    added_objects = []

    def _capture_add(obj):
        if isinstance(obj, User) and obj.id is None:
            obj.id = uuid4()
        added_objects.append(obj)

    mock_async_session.add.side_effect = _capture_add

    token_data = {
        "access_token": "g-access",
        "refresh_token": "g-refresh",
        "userinfo": {
            "sub": "google-sub-2",
            "email": "NewUser@Example.com",
            "name": "New User",
            "picture": "https://img/new.png",
            "email_verified": True,
        },
    }

    with (
        patch.object(
            google_auth_service._oauth.google,
            "authorize_access_token",
            new_callable=AsyncMock,
            return_value=token_data,
        ),
        patch(
            "app.services.auth.google_auth_service.local_auth_service.create_token_pair",
            new_callable=AsyncMock,
            return_value=("access-2", "refresh-2"),
        ),
    ):
        resp = await google_auth_service.handle_google_callback(req, mock_async_session)

    assert resp.status_code == 302
    assert len(added_objects) == 2
    created_user, created_oauth = added_objects
    assert isinstance(created_user, User)
    assert created_user.email == "newuser@example.com"
    assert created_user.is_verified is True
    assert isinstance(created_oauth, OAuthAccount)
    assert created_oauth.provider_user_id == "google-sub-2"
    mock_async_session.flush.assert_awaited_once()
    mock_async_session.commit.assert_awaited_once()
    mock_async_session.refresh.assert_awaited_once_with(created_user)


@pytest.mark.anyio
async def test_handle_google_callback_links_existing_email_user(mock_async_session):
    req = _make_request()
    mock_async_session.refresh = AsyncMock()
    existing_user = SimpleNamespace(
        id=uuid4(),
        email="linked@example.com",
        username=None,
        full_name=None,
        profile_picture_url=None,
        is_active=True,
        is_verified=False,
    )
    mock_async_session.scalar.side_effect = [None, existing_user]

    token_data = {
        "access_token": "g-access",
        "refresh_token": None,
        "userinfo": {
            "sub": "google-sub-3",
            "email": "linked@example.com",
            "name": "Linked Name",
            "picture": "https://img/linked.png",
            "email_verified": True,
        },
    }

    with (
        patch.object(
            google_auth_service._oauth.google,
            "authorize_access_token",
            new_callable=AsyncMock,
            return_value=token_data,
        ),
        patch(
            "app.services.auth.google_auth_service.local_auth_service.create_token_pair",
            new_callable=AsyncMock,
            return_value=("access-3", "refresh-3"),
        ),
    ):
        resp = await google_auth_service.handle_google_callback(req, mock_async_session)

    assert resp.status_code == 302
    assert existing_user.full_name == "Linked Name"
    assert existing_user.profile_picture_url == "https://img/linked.png"
    assert existing_user.is_verified is True
    mock_async_session.add.assert_called_once()
    mock_async_session.commit.assert_awaited_once()
