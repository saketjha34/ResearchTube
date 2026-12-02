"""
Unit tests for YouTube tools (app/tools/youtube_tools.py).
"""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.tools.youtube_tools import (
    _fetch_transcript_with_fallback,
    fetch_oembed_details,
    get_batch_video_details,
    get_video_details,
    get_video_transcript,
    search_youtube,
)


def test_search_youtube_validates_query_and_parses_results():
    with pytest.raises(ValueError, match="cannot be empty"):
        search_youtube.func("   ")

    mock_yt = MagicMock()
    mock_yt.search().list().execute.return_value = {
        "items": [
            {
                "id": {"videoId": "abc123DEF45"},
                "snippet": {
                    "title": "FastAPI Tutorial",
                    "description": "Learn FastAPI",
                    "channelTitle": "DevChannel",
                    "publishedAt": "2026-01-01T00:00:00Z",
                },
            }
        ]
    }

    with patch("app.tools.youtube_tools.youtube", mock_yt):
        results = search_youtube.func("FastAPI", max_results=5)

    assert len(results) == 1
    assert results[0]["video_id"] == "abc123DEF45"
    assert results[0]["url"] == "https://www.youtube.com/watch?v=abc123DEF45"


def test_fetch_oembed_details_handles_empty_and_success():
    empty = fetch_oembed_details("")
    assert empty["success"] is False

    payload = json.dumps({"title": "OEmbed Title", "author_name": "Creator", "thumbnail_url": "https://img"}).encode()
    mock_resp = MagicMock()
    mock_resp.read.return_value = payload
    mock_resp.__enter__.return_value = mock_resp

    with patch("app.tools.youtube_tools.urllib.request.urlopen", return_value=mock_resp):
        res = fetch_oembed_details("abc123DEF45")

    assert res["success"] is True
    assert res["title"] == "OEmbed Title"
    assert res["channel"] == "Creator"


def test_get_video_details_falls_back_to_oembed_on_api_error():
    with pytest.raises(ValueError, match="video_id cannot be empty"):
        get_video_details.func("")

    mock_yt = MagicMock()
    mock_yt.videos().list().execute.side_effect = RuntimeError("quotaExceeded")

    with (
        patch("app.tools.youtube_tools.youtube", mock_yt),
        patch(
            "app.tools.youtube_tools.fetch_oembed_details",
            return_value={"success": True, "video_id": "abc123DEF45", "title": "Fallback Title"},
        ) as mock_oembed,
    ):
        details = get_video_details.func("abc123DEF45")

    assert details["title"] == "Fallback Title"
    mock_oembed.assert_called_once_with("abc123DEF45")


def test_get_batch_video_details_parses_statistics():
    assert get_batch_video_details([]) == {}

    mock_yt = MagicMock()
    mock_yt.videos().list().execute.return_value = {
        "items": [
            {
                "id": "abc123DEF45",
                "snippet": {"title": "Batch Video", "channelTitle": "Chan"},
                "statistics": {"viewCount": "100", "likeCount": "10", "commentCount": "2"},
            }
        ]
    }

    with patch("app.tools.youtube_tools.youtube", mock_yt):
        batch = get_batch_video_details(["abc123DEF45"])

    assert batch["abc123DEF45"]["views"] == "100"
    assert batch["abc123DEF45"]["likes"] == "10"


def test_fetch_transcript_with_fallback_uses_layer_2_when_layer_1_fails():
    mock_api = MagicMock()
    mock_api.fetch.side_effect = [
        RuntimeError("No English"),
        [SimpleNamespace(text="Hola mundo")],
    ]

    with (
        patch("app.tools.youtube_tools._build_transcript_api", return_value=mock_api),
        patch("app.tools.youtube_tools.os.getenv", return_value=""),
    ):
        text, lang = _fetch_transcript_with_fallback("abc123DEF45")

    assert text == "Hola mundo"
    assert lang == "variant"


def test_get_video_transcript_formats_and_truncates():
    assert "cannot be empty" in get_video_transcript.func("")

    with patch("app.tools.youtube_tools._fetch_transcript_with_fallback", return_value=(None, None)):
        assert "no transcript found" in get_video_transcript.func("abc123DEF45")

    with patch("app.tools.youtube_tools._fetch_transcript_with_fallback", return_value=("0123456789", "en")):
        out = get_video_transcript.func("abc123DEF45", max_chars=5)

    assert out == "[Language: en]\n\n01234"
