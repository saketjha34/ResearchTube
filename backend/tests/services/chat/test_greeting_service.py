"""Unit tests for app.services.chat.greeting_service."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from app.services.chat.greeting_service import (
    _CHANNEL_STATS_CACHE,
    _format_subscriber_count,
    GreetingService,
)


def test_format_subscriber_count():
    assert _format_subscriber_count(None) is None
    assert _format_subscriber_count(500) == "500"
    assert _format_subscriber_count(58_300) == "58.3K"
    assert _format_subscriber_count(1_570_000) == "1.57M"
    assert _format_subscriber_count(2_000_000) == "2M"


def test_get_chat_greeting_name_resolution():
    svc = GreetingService()

    res_override = svc.get_chat_greeting(
        user=SimpleNamespace(full_name="Saket Kumar", email="s@example.com"),
        name_override="  Alex  ",
    )
    assert res_override.user_name == "Alex"
    assert "Alex" in res_override.greeting
    assert len(res_override.sentences) == 30

    res_full = svc.get_chat_greeting(user=SimpleNamespace(full_name="Saket Kumar", email="s@example.com"))
    assert res_full.user_name == "Saket"

    res_email = svc.get_chat_greeting(user=SimpleNamespace(full_name="  ", email="dev@example.com"))
    assert res_email.user_name == "dev"

    res_anon = svc.get_chat_greeting(user=None)
    assert res_anon.user_name == "there"


@pytest.mark.anyio
async def test_list_available_videos_enriches_channel_and_metadata(mock_async_session):
    _CHANNEL_STATS_CACHE.clear()
    svc = GreetingService()

    video = SimpleNamespace(
        id=uuid4(),
        video_id="dQw4w9WgXcQ",
        title="FastAPI Deep Dive",
        channel="TechChan",
        url=None,
        views=1200,
        likes=100,
        comments=15,
        published_at=None,
        description=None,
    )
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [video]
    mock_async_session.execute.return_value = mock_result

    mock_yt = MagicMock()
    mock_yt.videos().list().execute.return_value = {
        "items": [
            {
                "id": "dQw4w9WgXcQ",
                "snippet": {
                    "channelId": "UC123",
                    "channelTitle": "TechChan",
                    "publishedAt": "2026-01-15T10:00:00Z",
                    "description": "Full tutorial description",
                },
            }
        ]
    }
    mock_yt.channels().list().execute.return_value = {
        "items": [
            {
                "id": "UC123",
                "statistics": {"subscriberCount": "150000"},
                "snippet": {
                    "title": "TechChan",
                    "thumbnails": {"default": {"url": "https://img/avatar.jpg"}},
                },
            }
        ]
    }

    with patch("app.tools.youtube_tools.youtube", mock_yt):
        resp = await svc.list_available_videos(mock_async_session, uuid4())

    assert resp.total == 1
    item = resp.videos[0]
    assert item.youtube_video_id == "dQw4w9WgXcQ"
    assert item.subscribers == "150K"
    assert item.subscriber_count == 150000
    assert item.channel_avatar == "https://img/avatar.jpg"
    assert item.description == "Full tutorial description"
    assert isinstance(item.published_at, datetime)
    mock_async_session.commit.assert_awaited_once()


@pytest.mark.anyio
async def test_list_available_videos_handles_youtube_api_failure(mock_async_session):
    _CHANNEL_STATS_CACHE.clear()
    svc = GreetingService()

    video = SimpleNamespace(
        id=uuid4(),
        video_id="abc123DEF45",
        title="Fallback Video",
        channel="SomeChan",
        url="https://www.youtube.com/watch?v=abc123DEF45",
        views=10,
        likes=1,
        comments=0,
        published_at=datetime(2026, 2, 1, tzinfo=timezone.utc),
        description="Existing desc",
    )
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [video]
    mock_async_session.execute.return_value = mock_result

    mock_yt = MagicMock()
    mock_yt.videos().list().execute.side_effect = RuntimeError("quota exceeded")

    with patch("app.tools.youtube_tools.youtube", mock_yt):
        resp = await svc.list_available_videos(mock_async_session, uuid4())

    assert resp.total == 1
    assert resp.videos[0].title == "Fallback Video"
    assert resp.videos[0].subscribers is None
