"""Unit tests for app.routes.auth.profile_routes."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.limiter import limiter
from app.db.database import get_db
from app.main import app
from app.services.auth.security_deps import get_current_user


def _sample_user():
    return SimpleNamespace(
        id=uuid4(),
        email="profile@example.com",
        username="profuser",
        full_name="Profile User",
        profile_picture_url=None,
        is_active=True,
        is_verified=True,
    )


@pytest.fixture
def profile_client(mock_async_session):
    prev_enabled = limiter.enabled
    limiter.enabled = False
    user = _sample_user()
    app.dependency_overrides[get_db] = lambda: mock_async_session
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        yield TestClient(app, raise_server_exceptions=False), user
    finally:
        app.dependency_overrides.clear()
        limiter.enabled = prev_enabled


def test_get_profile_authenticated_and_unauthenticated(profile_client):
    client, user = profile_client

    resp = client.get("/auth/me")
    assert resp.status_code == 200
    assert resp.json()["email"] == user.email
    assert resp.json()["username"] == "profuser"

    # Without get_current_user override, OAuth2PasswordBearer rejects missing token with 401
    app.dependency_overrides.pop(get_current_user, None)
    resp_401 = client.get("/auth/me")
    assert resp_401.status_code == 401

    assert client.delete("/auth/me").status_code == 405


def test_update_profile_success_and_error(profile_client):
    client, user = profile_client
    updated_user = SimpleNamespace(**{**user.__dict__, "full_name": "Updated Name", "username": "newname"})

    with patch(
        "app.routes.auth.profile_routes.profile_service.update_user_profile",
        new_callable=AsyncMock,
        return_value=updated_user,
    ):
        resp = client.patch("/auth/me", json={"full_name": "Updated Name", "username": "newname"})
    assert resp.status_code == 200
    assert resp.json()["full_name"] == "Updated Name"
    assert resp.json()["username"] == "newname"

    with patch(
        "app.routes.auth.profile_routes.profile_service.update_user_profile",
        new_callable=AsyncMock,
        side_effect=ValueError("This username is already taken."),
    ):
        resp_400 = client.patch("/auth/me", json={"username": "taken"})
    assert resp_400.status_code == 400
    assert "already taken" in resp_400.json()["detail"]


def test_change_password_routes(profile_client):
    client, _ = profile_client

    resp_same = client.post(
        "/auth/change-password",
        json={"current_password": "samepassword", "new_password": "samepassword"},
    )
    assert resp_same.status_code == 400
    assert "must be different" in resp_same.json()["detail"]

    with patch(
        "app.routes.auth.profile_routes.profile_service.change_password",
        new_callable=AsyncMock,
        side_effect=ValueError("Current password is incorrect."),
    ):
        resp_wrong = client.post(
            "/auth/change-password",
            json={"current_password": "wrongpassword", "new_password": "newpassword123"},
        )
    assert resp_wrong.status_code == 400

    with patch(
        "app.routes.auth.profile_routes.profile_service.change_password",
        new_callable=AsyncMock,
    ) as mock_change:
        resp_ok = client.post(
            "/auth/change-password",
            json={"current_password": "oldpassword123", "new_password": "newpassword123"},
        )
    assert resp_ok.status_code == 200
    assert resp_ok.json() == {"message": "Password updated successfully."}
    mock_change.assert_awaited_once()
