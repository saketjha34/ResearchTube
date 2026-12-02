"""
Unit tests for Agent 1 (research_agent.py) using pytest, unittest, and MagicMock.
"""

import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.agents.youtube.research_agent import (
    extract_all_youtube_video_ids,
    extract_youtube_video_id,
    plan_youtube_research,
    youtube_research_agent,
)
from app.schema.youtube import (
    VideoFields,
    YouTubeResearchRequest,
    YouTubeResearchResult,
    YouTubeVideoResult,
)


class TestYouTubeIdExtraction(unittest.TestCase):
    """Unit tests for YouTube URL and ID extraction helpers."""

    def test_extracts_watch_and_short_urls(self):
        text = (
            "Compare https://www.youtube.com/watch?v=abc123DEF45 "
            "and https://youtu.be/xyz987UVW12"
        )
        ids = extract_all_youtube_video_ids(text)
        self.assertEqual(ids, ["abc123DEF45", "xyz987UVW12"])

    def test_deduplicates_preserving_order(self):
        text = (
            "https://youtu.be/abc123DEF45 "
            "https://www.youtube.com/shorts/abc123DEF45"
        )
        self.assertEqual(extract_all_youtube_video_ids(text), ["abc123DEF45"])

    def test_natural_language_query_returns_empty(self):
        self.assertEqual(
            extract_all_youtube_video_ids("find best python fastapi tutorial"),
            [],
        )

    def test_extract_single_id_returns_first_or_none(self):
        self.assertEqual(
            extract_youtube_video_id("https://youtu.be/abc123DEF45"),
            "abc123DEF45",
        )
        self.assertIsNone(extract_youtube_video_id("   "))


@pytest.mark.anyio
async def test_plan_youtube_research_enforces_user_video_count():
    """Planner must preserve user-requested num_videos even if LLM returns another count."""
    llm_plan = YouTubeResearchRequest(
        topic="LangGraph tutorial",
        video_count=15,
        search_videos=True,
        get_details=True,
        get_transcript=True,
        fields=VideoFields(title=True),
    )

    mock_planner = MagicMock()
    mock_planner.invoke.return_value = llm_plan

    with patch("app.agents.youtube.research_agent.planner_llm", mock_planner):
        result = await plan_youtube_research("LangGraph tutorial", num_videos=4)

    assert result.video_count == 4
    mock_planner.invoke.assert_called_once()


@pytest.mark.anyio
async def test_youtube_research_agent_rejects_empty_query():
    with pytest.raises(ValueError, match="Research query cannot be empty"):
        await youtube_research_agent("   ", num_videos=3)


@pytest.mark.anyio
async def test_youtube_research_agent_rejects_invalid_video_count():
    with pytest.raises(ValueError, match="num_videos must be at least 1"):
        await youtube_research_agent("Python tutorial", num_videos=0)


@pytest.mark.anyio
async def test_youtube_research_agent_direct_url_skips_planner():
    """When query is a direct YouTube URL, planner_llm is skipped and collector receives the ID."""
    mock_video = YouTubeVideoResult(video_id="abc123DEF45", title="Direct Video")

    with (
        patch("app.agents.youtube.research_agent.plan_youtube_research", new_callable=AsyncMock) as mock_plan,
        patch(
            "app.agents.youtube.research_agent.collect_video_data",
            new_callable=AsyncMock,
            return_value=[mock_video],
        ) as mock_collect,
    ):
        res = await youtube_research_agent(
            "https://www.youtube.com/watch?v=abc123DEF45",
            num_videos=1,
        )

    assert isinstance(res, YouTubeResearchResult)
    assert len(res.videos) == 1
    assert res.videos[0].video_id == "abc123DEF45"
    mock_plan.assert_not_awaited()
    mock_collect.assert_awaited_once()
    assert mock_collect.call_args.kwargs["direct_video_ids"] == ["abc123DEF45"]


@pytest.mark.anyio
async def test_youtube_research_agent_runs_planner_and_collector(sample_research_request, sample_video_result):
    """Standard topic query invokes planner then collector and returns YouTubeResearchResult."""
    with (
        patch(
            "app.agents.youtube.research_agent.plan_youtube_research",
            new_callable=AsyncMock,
            return_value=sample_research_request,
        ) as mock_plan,
        patch(
            "app.agents.youtube.research_agent.collect_video_data",
            new_callable=AsyncMock,
            return_value=[sample_video_result],
        ) as mock_collect,
    ):
        res = await youtube_research_agent("FastAPI tutorial", num_videos=2)

    assert len(res.videos) == 1
    assert res.research_request.video_count == 2
    mock_plan.assert_awaited_once_with(user_query="FastAPI tutorial", num_videos=2)
    mock_collect.assert_awaited_once()
