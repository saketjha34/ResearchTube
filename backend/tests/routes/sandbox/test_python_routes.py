"""Unit tests for app.routes.sandbox.python."""

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient

from app.core.limiter import limiter
from app.external_services.e2b_sandbox import SandboxExecutionResult
from app.main import app


@pytest.fixture
def sandbox_client():
    prev_enabled = limiter.enabled
    limiter.enabled = False
    try:
        yield TestClient(app, raise_server_exceptions=False)
    finally:
        limiter.enabled = prev_enabled


def test_python_execute_routes_and_validation(sandbox_client):
    mock_res = SandboxExecutionResult(
        success=True,
        stdout="42\n",
        stderr="",
        results=["42"],
        duration_ms=15.0,
        packages_installed=["numpy"],
    )

    with patch(
        "app.routes.sandbox.python.e2b_sandbox_service.execute_python_code",
        new_callable=AsyncMock,
        return_value=mock_res,
    ) as mock_exec:
        for path in ["/sandbox/python/execute", "/sandbox/execute", "/sandbox/execute-python"]:
            resp = sandbox_client.post(path, json={"code": "print(42)", "timeout": 20})
            assert resp.status_code == 200
            data = resp.json()
            assert data["success"] is True
            assert data["stdout"] == "42\n"
            assert data["packages_installed"] == ["numpy"]
        assert mock_exec.await_count == 3

    assert sandbox_client.post("/sandbox/python/execute", json={}).status_code == 422
    assert sandbox_client.get("/sandbox/python/execute").status_code == 405


@pytest.mark.anyio
async def test_python_stream_routes_sse():
    prev_enabled = limiter.enabled
    limiter.enabled = False

    async def _mock_stream(*_args, **_kwargs):
        yield 'event: status\ndata: {"message": "Running"}\n\n'
        yield 'event: stdout\ndata: {"text": "ok"}\n\n'
        yield 'event: done\ndata: {"success": true}\n\n'

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            with patch(
                "app.routes.sandbox.python.e2b_sandbox_service.execute_python_stream",
                side_effect=_mock_stream,
            ):
                for path in ["/sandbox/python/stream", "/sandbox/stream", "/sandbox/execute-stream"]:
                    resp = await ac.post(path, json={"code": "print('ok')"})
                    assert resp.status_code == 200
                    assert "text/event-stream" in resp.headers["content-type"]
                    assert "event: status" in resp.text
                    assert "event: done" in resp.text
    finally:
        limiter.enabled = prev_enabled
