"""
Unit tests for DuckDuckGoClient (app/external_services/duckduckgo.py).
"""

import asyncio
from unittest.mock import patch

import pytest

from app.external_services.duckduckgo import DuckDuckGoClient


@pytest.mark.anyio
async def test_search_empty_query_returns_empty_list():
    client = DuckDuckGoClient()
    with patch.object(client, "_sync_search") as mock_sync:
        res = await client.search("   ")
    assert res == []
    mock_sync.assert_not_called()


@pytest.mark.anyio
async def test_search_returns_formatted_results_and_clamps_limit():
    client = DuckDuckGoClient()
    mock_results = [
        {
            "title": "FastAPI Docs",
            "url": "https://fastapi.tiangolo.com",
            "description": "Official docs",
            "snippet": "Official docs",
            "markdown": "Official docs",
        }
    ]

    with patch.object(client, "_sync_search", return_value=mock_results) as mock_sync:
        res = await client.search("  fastapi  ", limit=50)

    assert res == mock_results
    mock_sync.assert_called_once_with("fastapi", 10)


@pytest.mark.anyio
async def test_search_returns_empty_on_timeout():
    client = DuckDuckGoClient(timeout=0.01)

    with (
        patch("app.external_services.duckduckgo.asyncio.to_thread", new=lambda *args, **kwargs: None),
        patch("app.external_services.duckduckgo.asyncio.wait_for", side_effect=asyncio.TimeoutError),
    ):
        res = await client.search("python")

    assert res == []


@pytest.mark.anyio
async def test_search_returns_empty_on_exception():
    client = DuckDuckGoClient()

    with patch.object(client, "_sync_search", side_effect=RuntimeError("network error")):
        res = await client.search("python")

    assert res == []
