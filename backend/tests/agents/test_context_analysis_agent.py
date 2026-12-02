"""
Unit tests for Agent 2 (context_analysis_agent.py) using pytest, unittest, and MagicMock.
"""

import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.agents.youtube.context_analysis_agent import (
    build_rag_context,
    context_analysis_agent,
    format_rag_context,
)
from app.schema.youtube import ResourceAnalysis, ResourceEvaluation


class TestFormatRagContext(unittest.TestCase):
    """Unit tests for RAG context formatting."""

    def test_formats_chunks_and_missing_transcript_notice(self):
        rag_context = [
            {
                "video_id": "vid_1",
                "title": "Video One",
                "channel": "Channel A",
                "url": "https://youtu.be/vid_1",
                "views": 1000,
                "likes": 50,
                "transcript_available": True,
                "chunks": [{"text": "Asyncio event loop explained.", "similarity": 0.91}],
            },
            {
                "video_id": "vid_2",
                "title": "Video Two",
                "channel": "Channel B",
                "url": "https://youtu.be/vid_2",
                "views": 500,
                "likes": 20,
                "transcript_available": False,
                "chunks": [],
            },
        ]

        formatted = format_rag_context(rag_context)
        self.assertIn("Video One", formatted)
        self.assertIn("Asyncio event loop explained.", formatted)
        self.assertIn("[NO TRANSCRIPT CHUNKS AVAILABLE]", formatted)


@pytest.mark.anyio
async def test_build_rag_context_skips_retrieval_when_uuid_missing(mock_async_session, sample_video_result, sample_run_id):
    """If video_id_map lacks the video UUID, retriever should not be called."""
    mock_retriever = MagicMock()
    mock_retriever.similarity_search = AsyncMock()

    with patch("app.agents.youtube.context_analysis_agent.retriever", mock_retriever):
        ctx = await build_rag_context(
            session=mock_async_session,
            user_query="FastAPI",
            videos=[sample_video_result],
            video_id_map={},
            research_run_id=sample_run_id,
        )

    assert len(ctx) == 1
    assert ctx[0]["chunks"] == []
    mock_retriever.similarity_search.assert_not_awaited()


@pytest.mark.anyio
async def test_context_analysis_agent_rejects_empty_videos(mock_async_session, sample_research_request, sample_run_id):
    from app.schema.youtube import YouTubeResearchResult

    empty_res = YouTubeResearchResult(research_request=sample_research_request, videos=[])
    with pytest.raises(ValueError, match="No YouTube videos available"):
        await context_analysis_agent(
            session=mock_async_session,
            user_query="FastAPI",
            research_result=empty_res,
            video_id_map={},
            research_run_id=sample_run_id,
        )


@pytest.mark.anyio
async def test_context_analysis_agent_sorts_and_reconciles_titles(
    mock_async_session, sample_research_result, sample_video_result, sample_run_id
):
    """Evaluations are sorted by rank and blank/null titles are filled from Agent 1 metadata."""
    llm_output = ResourceAnalysis(
        evaluations=[
            ResourceEvaluation(
                rank=2,
                video_id=sample_video_result.video_id,
                title="None",
                relevance_score=8.0,
                educational_quality_score=8.0,
                coverage_score=8.0,
                overall_score=8.0,
                beginner_friendly=True,
                recommendation_reason="Solid overview",
            ),
            ResourceEvaluation(
                rank=1,
                video_id="other_vid",
                title="Rank 1 Video",
                relevance_score=9.5,
                educational_quality_score=9.5,
                coverage_score=9.0,
                overall_score=9.3,
                beginner_friendly=True,
                recommendation_reason="Best deep dive",
            ),
        ],
        ranking_summary="Summary",
    )

    mock_analysis_llm = MagicMock()
    mock_analysis_llm.invoke.return_value = llm_output

    with (
        patch("app.agents.youtube.context_analysis_agent.build_rag_context", new_callable=AsyncMock, return_value=[]),
        patch("app.agents.youtube.context_analysis_agent.analysis_llm", mock_analysis_llm),
    ):
        result = await context_analysis_agent(
            session=mock_async_session,
            user_query="FastAPI",
            research_result=sample_research_result,
            video_id_map={sample_video_result.video_id: uuid4()},
            research_run_id=sample_run_id,
        )

    assert [e.rank for e in result.evaluations] == [1, 2]
    assert result.evaluations[1].title == sample_video_result.title


@pytest.mark.anyio
async def test_context_analysis_agent_builds_fallback_on_empty_evaluations(
    mock_async_session, sample_research_result, sample_video_result, sample_run_id
):
    """If LLM returns an empty evaluations list, a fallback evaluation is built per video."""
    mock_analysis_llm = MagicMock()
    mock_analysis_llm.invoke.return_value = ResourceAnalysis(evaluations=[], ranking_summary="Empty")

    with (
        patch("app.agents.youtube.context_analysis_agent.build_rag_context", new_callable=AsyncMock, return_value=[]),
        patch("app.agents.youtube.context_analysis_agent.analysis_llm", mock_analysis_llm),
    ):
        result = await context_analysis_agent(
            session=mock_async_session,
            user_query="FastAPI",
            research_result=sample_research_result,
            video_id_map={sample_video_result.video_id: uuid4()},
            research_run_id=sample_run_id,
        )

    assert len(result.evaluations) == 1
    assert result.evaluations[0].video_id == sample_video_result.video_id
    assert result.evaluations[0].rank == 1
