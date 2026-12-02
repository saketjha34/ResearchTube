"""Unit tests for app.routes.auth.google_routes."""

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.responses import RedirectResponse
from httpx import ASGITransport, AsyncClient

from app.core.limiter import limiter
from app.db.database import get_db
from app.main import app


@pytest.mark.anyio
async def test_google_login_and_callback_routes(mock_async_session):
    prev_enabled = limiter.enabled
    limiter.enabled = False
    app.dependency_overrides[get_db] = lambda: mock_async_session

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
            follow_redirects=False,
        ) as ac:
            with patch(
                "app.routes.auth.google_routes.google_auth_service.get_authorization_redirect",
                new_callable=AsyncMock,
                return_value=RedirectResponse(
                    url="https://accounts.google.com/o/oauth2/v2/auth", status_code=302
                ),
            ) as mock_redirect:
                resp_login = await ac.get("/auth/google", params={"prompt": "consent"})
            assert resp_login.status_code == 302
            assert resp_login.headers["location"] == "https://accounts.google.com/o/oauth2/v2/auth"
            assert mock_redirect.await_args.args[1] == "consent"

            with patch(
                "app.routes.auth.google_routes.google_auth_service.handle_google_callback",
                new_callable=AsyncMock,
                return_value=RedirectResponse(
                    url="http://localhost:3000/auth/callback#access_token=abc", status_code=302
                ),
            ) as mock_cb:
                resp_cb = await ac.get("/auth/google/callback", params={"code": "oauth-code"})
            assert resp_cb.status_code == 302
            assert "#access_token=abc" in resp_cb.headers["location"]
            mock_cb.assert_awaited_once()

            resp_405 = await ac.post("/auth/google")
            assert resp_405.status_code == 405
    finally:
        app.dependency_overrides.clear()
        limiter.enabled = prev_enabled
