"""Unit tests for app.routes.sandbox.cpp."""

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient

from app.core.limiter import limiter
from app.external_services.e2b_sandbox import CPPSandboxExecutionResult
from app.main import app


@pytest.fixture
def cpp_client():
    prev_enabled = limiter.enabled
    limiter.enabled = False
    try:
        yield TestClient(app, raise_server_exceptions=False)
    finally:
        limiter.enabled = prev_enabled


def test_cpp_execute_routes_and_validation(cpp_client):
    mock_res = CPPSandboxExecutionResult(
        success=True,
        stdout="Hello C++\n",
        compile_time_ms=50.0,
        execution_time_ms=5.0,
        duration_ms=55.0,
        exit_code=0,
    )

    with patch(
        "app.routes.sandbox.cpp.e2b_sandbox_service.execute_cpp_code",
        new_callable=AsyncMock,
        return_value=mock_res,
    ) as mock_exec:
        for path in ["/sandbox/cpp/execute", "/sandbox/execute-cpp"]:
            resp = cpp_client.post(
                path,
                json={"code": "int main(){}", "stdin": "1", "compiler_flags": "-std=c++20"},
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["success"] is True
            assert data["stdout"] == "Hello C++\n"
            assert data["exit_code"] == 0
        assert mock_exec.await_count == 2

    assert cpp_client.post("/sandbox/cpp/execute", json={}).status_code == 422
    assert cpp_client.get("/sandbox/cpp/execute").status_code == 405


@pytest.mark.anyio
async def test_cpp_stream_routes_sse():
    prev_enabled = limiter.enabled
    limiter.enabled = False

    async def _mock_stream(*_args, **_kwargs):
        yield 'event: status\ndata: {"message": "Compiling"}\n\n'
        yield 'event: stdout\ndata: {"text": "42"}\n\n'
        yield 'event: done\ndata: {"success": true}\n\n'

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            with patch(
                "app.routes.sandbox.cpp.e2b_sandbox_service.execute_cpp_stream",
                side_effect=_mock_stream,
            ):
                for path in ["/sandbox/cpp/stream", "/sandbox/stream-cpp"]:
                    resp = await ac.post(path, json={"code": "int main(){}"})
                    assert resp.status_code == 200
                    assert "text/event-stream" in resp.headers["content-type"]
                    assert "event: status" in resp.text
                    assert "event: done" in resp.text
    finally:
        limiter.enabled = prev_enabled
