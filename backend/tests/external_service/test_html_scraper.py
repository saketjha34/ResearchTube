"""
Unit tests for HTMLScraper (app/external_services/html_scraper.py).
"""

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.external_services.html_scraper import HTMLScraper


@pytest.mark.anyio
async def test_scrape_rejects_non_http_url():
    scraper = HTMLScraper()
    assert await scraper.scrape("ftp://example.com") is None
    assert await scraper.scrape("") is None


@pytest.mark.anyio
async def test_scrape_returns_none_on_http_error():
    scraper = HTMLScraper()
    mock_resp = MagicMock(status_code=404, text="Not Found")

    mock_client = AsyncMock()
    mock_client.get.return_value = mock_resp
    mock_client.__aenter__.return_value = mock_client

    with patch("app.external_services.html_scraper.httpx.AsyncClient", return_value=mock_client):
        res = await scraper.scrape("https://example.com/missing")

    assert res is None


@pytest.mark.anyio
async def test_scrape_extracts_main_content_and_drops_boilerplate():
    scraper = HTMLScraper()
    html = """
    <html>
      <head><script>console.log('ignore')</script></head>
      <body>
        <nav>Home | About</nav>
        <main>
          <h1>Async Python Guide</h1>
          <p>Use asyncio and httpx for high concurrency.</p>
        </main>
        <footer>Copyright 2026</footer>
      </body>
    </html>
    """
    mock_resp = MagicMock(status_code=200, text=html)
    mock_client = AsyncMock()
    mock_client.get.return_value = mock_resp
    mock_client.__aenter__.return_value = mock_client

    with patch("app.external_services.html_scraper.httpx.AsyncClient", return_value=mock_client):
        res = await scraper.scrape("https://example.com/guide")

    assert res is not None
    assert "Async Python Guide" in res
    assert "Use asyncio and httpx for high concurrency." in res
    assert "Home | About" not in res
    assert "Copyright 2026" not in res
    assert "console.log" not in res


@pytest.mark.anyio
async def test_scrape_returns_none_on_timeout():
    scraper = HTMLScraper(timeout=1.0)
    mock_client = AsyncMock()
    mock_client.get.side_effect = httpx.TimeoutException("timed out")
    mock_client.__aenter__.return_value = mock_client

    with patch("app.external_services.html_scraper.httpx.AsyncClient", return_value=mock_client):
        res = await scraper.scrape("https://example.com/slow")

    assert res is None
