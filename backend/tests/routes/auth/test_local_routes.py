"""Unit tests for app.routes.auth.local_routes."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from sqlalchemy.exc import IntegrityError

from app.core.limiter import limiter
from app.db.database import get_db
from app.main import app


def _sample_user():
    return SimpleNamespace(
        id=uuid4(),
        email="user@example.com",
        username="testuser",
        full_name="Test User",
        profile_picture_url=None,
        is_active=True,
        is_verified=False,
    )


@pytest.fixture
def auth_client(mock_async_session):
    prev_enabled = limiter.enabled
    limiter.enabled = False
    app.dependency_overrides[get_db] = lambda: mock_async_session
    try:
        yield TestClient(app, raise_server_exceptions=False)
    finally:
        app.dependency_overrides.clear()
        limiter.enabled = prev_enabled


@pytest.mark.anyio
async def test_register_success_and_errors(mock_async_session):
    prev_enabled = limiter.enabled
    limiter.enabled = False
    app.dependency_overrides[get_db] = lambda: mock_async_session
    user = _sample_user()

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            with (
                patch(
                    "app.routes.auth.local_routes.local_auth_service.create_local_user",
                    new_callable=AsyncMock,
                    return_value=user,
                ),
                patch(
                    "app.routes.auth.local_routes.local_auth_service.create_token_pair",
                    new_callable=AsyncMock,
                    return_value=("access-1", "refresh-1"),
                ),
            ):
                resp = await ac.post(
                    "/auth/register",
                    json={
                        "email": "user@example.com",
                        "password": "password123",
                        "username": "testuser",
                        "full_name": "Test User",
                    },
                )
            assert resp.status_code == 201
            body = resp.json()
            assert body["access_token"] == "access-1"
            assert body["refresh_token"] == "refresh-1"
            assert body["user"]["email"] == "user@example.com"

            with patch(
                "app.routes.auth.local_routes.local_auth_service.create_local_user",
                new_callable=AsyncMock,
                side_effect=ValueError("A user with this email already exists."),
            ):
                resp_val = await ac.post(
                    "/auth/register",
                    json={"email": "user@example.com", "password": "password123"},
                )
            assert resp_val.status_code == 400
            assert "email already exists" in resp_val.json()["detail"]

            with patch(
                "app.routes.auth.local_routes.local_auth_service.create_local_user",
                new_callable=AsyncMock,
                side_effect=IntegrityError("stmt", {}, Exception("duplicate username")),
            ):
                resp_int = await ac.post(
                    "/auth/register",
                    json={"email": "user@example.com", "password": "password123"},
                )
            assert resp_int.status_code == 400
            assert "username already exists" in resp_int.json()["detail"]

            resp_422 = await ac.post(
                "/auth/register",
                json={"email": "not-an-email", "password": "short"},
            )
            assert resp_422.status_code == 422
    finally:
        app.dependency_overrides.clear()
        limiter.enabled = prev_enabled


def test_login_success_unauthorized_and_method_not_allowed(auth_client):
    user = _sample_user()

    with (
        patch(
            "app.routes.auth.local_routes.local_auth_service.authenticate_user",
            new_callable=AsyncMock,
            return_value=user,
        ),
        patch(
            "app.routes.auth.local_routes.local_auth_service.create_token_pair",
            new_callable=AsyncMock,
            return_value=("access-login", "refresh-login"),
        ),
    ):
        resp = auth_client.post(
            "/auth/login",
            data={"username": "user@example.com", "password": "password123"},
        )
    assert resp.status_code == 200
    assert resp.json()["access_token"] == "access-login"

    with patch(
        "app.routes.auth.local_routes.local_auth_service.authenticate_user",
        new_callable=AsyncMock,
        return_value=None,
    ):
        resp_401 = auth_client.post(
            "/auth/login",
            data={"username": "user@example.com", "password": "wrong"},
        )
    assert resp_401.status_code == 401
    assert resp_401.json()["detail"] == "Invalid email or password."

    assert auth_client.get("/auth/login").status_code == 405


def test_refresh_and_logout_routes(auth_client):
    user = _sample_user()
    session_obj = SimpleNamespace(user_id=user.id)

    with (
        patch(
            "app.routes.auth.local_routes.local_auth_service.rotate_refresh_token",
            new_callable=AsyncMock,
            return_value=("new-access", "new-refresh"),
        ),
        patch(
            "app.routes.auth.local_routes.local_auth_service.get_refresh_session",
            new_callable=AsyncMock,
            return_value=session_obj,
        ),
        patch(
            "app.routes.auth.local_routes.profile_service.get_user_by_id",
            new_callable=AsyncMock,
            return_value=user,
        ),
    ):
        resp = auth_client.post("/auth/refresh", json={"refresh_token": "old-refresh"})
    assert resp.status_code == 200
    assert resp.json()["access_token"] == "new-access"
    assert resp.json()["refresh_token"] == "new-refresh"

    with patch(
        "app.routes.auth.local_routes.local_auth_service.rotate_refresh_token",
        new_callable=AsyncMock,
        side_effect=ValueError("Invalid refresh token."),
    ):
        resp_401 = auth_client.post("/auth/refresh", json={"refresh_token": "bad"})
    assert resp_401.status_code == 401

    with patch(
        "app.routes.auth.local_routes.local_auth_service.revoke_refresh_token",
        new_callable=AsyncMock,
    ) as mock_revoke:
        resp_logout = auth_client.post("/auth/logout", json={"refresh_token": "tok"})
    assert resp_logout.status_code == 200
    assert resp_logout.json() == {"message": "Successfully logged out."}
    mock_revoke.assert_awaited_once()


def test_forgot_verify_and_reset_password_routes(auth_client):
    with patch(
        "app.routes.auth.local_routes.forget_password_service.request_password_reset",
        new_callable=AsyncMock,
    ) as mock_req:
        resp_fp = auth_client.post("/auth/forgot-password", json={"identifier": "user@example.com"})
    assert resp_fp.status_code == 200
    mock_req.assert_awaited_once()

    with patch(
        "app.routes.auth.local_routes.forget_password_service.verify_reset_token",
        new_callable=AsyncMock,
        return_value={"valid": True, "email_masked": "u***r@example.com"},
    ):
        resp_ver = auth_client.get("/auth/verify-reset-token", params={"token": "valid-tok"})
    assert resp_ver.status_code == 200
    assert resp_ver.json() == {"valid": True, "email_masked": "u***r@example.com"}

    with patch(
        "app.routes.auth.local_routes.forget_password_service.verify_reset_token",
        new_callable=AsyncMock,
        side_effect=ValueError("This password reset link has expired."),
    ):
        resp_ver_err = auth_client.get("/auth/verify-reset-token", params={"token": "expired"})
    assert resp_ver_err.status_code == 400

    with patch(
        "app.routes.auth.local_routes.forget_password_service.reset_password",
        new_callable=AsyncMock,
    ):
        resp_reset = auth_client.post(
            "/auth/reset-password",
            json={
                "token": "valid-tok",
                "identifier": "user@example.com",
                "new_password": "newpassword123",
                "confirm_password": "newpassword123",
            },
        )
    assert resp_reset.status_code == 200

    with patch(
        "app.routes.auth.local_routes.forget_password_service.reset_password",
        new_callable=AsyncMock,
        side_effect=ValueError("Passwords do not match."),
    ):
        resp_reset_err = auth_client.post(
            "/auth/reset-password",
            json={
                "token": "valid-tok",
                "identifier": "user@example.com",
                "new_password": "newpassword123",
                "confirm_password": "otherpassword123",
            },
        )
    assert resp_reset_err.status_code == 400
