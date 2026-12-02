"""
Unit tests for web_search tool (app/tools/web_search.py).
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.external_services.firecrawl import FirecrawlError
from app.tools.web_search import (
    clean_snippet_text,
    execute_web_search,
    format_web_search_prompt,
    scrape_single_url,
    search_web_sources,
)


def test_clean_snippet_text_strips_markdown_and_truncates():
    raw = "## **FastAPI** [Docs](https://fastapi.tiangolo.com) ![img](a.png) <b>Guide</b>"
    cleaned = clean_snippet_text(raw, max_chars=240)
    assert cleaned == "FastAPI Docs Guide"

    assert clean_snippet_text("", fallback_url="https://www.example.com/a") == (
        "Verified search result from example.com"
    )
    long_text = " ".join(["token"] * 50)
    truncated = clean_snippet_text(long_text, max_chars=30)
    assert truncated.endswith("…")
    assert len(truncated) <= 32


@pytest.mark.anyio
async def test_scrape_single_url_falls_back_to_html_scraper():
    firecrawl = MagicMock(is_configured=True)
    firecrawl.scrape_page = AsyncMock(side_effect=RuntimeError("FC error"))
    html_scraper = MagicMock()
    html_scraper.scrape = AsyncMock(return_value="Clean HTML content")

    res = await scrape_single_url("https://example.com", "Example", firecrawl, html_scraper)
    assert res["content"] == "Clean HTML content"
    assert res["engine"] == "html_scraper"


@pytest.mark.anyio
async def test_search_web_sources_falls_back_to_duckduckgo_on_firecrawl_error():
    assert await search_web_sources("   ") == ([], "none")

    mock_fc = MagicMock(is_configured=True)
    mock_fc.search = AsyncMock(side_effect=FirecrawlError("rate limit", status_code=429))
    mock_ddgs = MagicMock()
    mock_ddgs.search = AsyncMock(
        return_value=[{"title": "Python Docs", "url": "https://docs.python.org", "snippet": "Welcome"}]
    )

    with (
        patch("app.tools.web_search.get_firecrawl_client", return_value=mock_fc),
        patch("app.tools.web_search.get_duckduckgo_client", return_value=mock_ddgs),
    ):
        sources, engine = await search_web_sources("python docs", limit=3)

    assert engine == "duckduckgo"
    assert len(sources) == 1
    assert sources[0]["title"] == "Python Docs"


@pytest.mark.anyio
async def test_execute_web_search_formats_results_and_handles_empty():
    msg, sources, engine = await execute_web_search("  ")
    assert engine == "none"
    assert sources == []
    assert "No query provided" in msg

    fake_sources = [{"index": 1, "title": "Title", "url": "https://example.com", "snippet": "Snip"}]
    fake_pages = [{"title": "Title", "url": "https://example.com", "content": "Live body"}]

    with (
        patch("app.tools.web_search.search_web_sources", new_callable=AsyncMock, return_value=(fake_sources, "duckduckgo")),
        patch("app.tools.web_search.scrape_top_sources", new_callable=AsyncMock, return_value=fake_pages),
    ):
        formatted, out_sources, out_engine = await execute_web_search("live query")

    assert out_engine == "duckduckgo"
    assert out_sources == fake_sources
    assert "Live body" in formatted
    assert "Verified Live Scraped Page Data" in format_web_search_prompt("q", fake_sources, fake_pages)
