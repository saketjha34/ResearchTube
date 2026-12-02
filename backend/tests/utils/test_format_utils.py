"""Unit tests for app.utils.format_utils."""

from app.utils.format_utils import get_youtube_thumbnail


def test_get_youtube_thumbnail():
    assert (
        get_youtube_thumbnail("dQw4w9WgXcQ")
        == "https://img.youtube.com/vi/dQw4w9WgXcQ/hqdefault.jpg"
    )
