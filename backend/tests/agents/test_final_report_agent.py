"""
Unit tests for Agent 3 (final_report_agent.py) using pytest, unittest, and MagicMock.
"""

import unittest
from unittest.mock import MagicMock, patch

import pytest

from app.agents.youtube.final_report_agent import (
    build_final_report_context,
    final_report_agent,
    format_final_report_context,
)
from app.schema.youtube import (
    FinalReport,
    FinalReportResource,
    ResourceAnalysis,
    YouTubeResearchResult,
    YouTubeVideoResult,
)


class TestFinalReportContextHelpers(unittest.TestCase):
    """Unit tests for merging and formatting Agent 1 + Agent 2 context."""

    def test_build_and_format_final_report_context(self):
        from app.schema.youtube import ResourceEvaluation, VideoFields, YouTubeResearchRequest

        req = YouTubeResearchRequest(topic="Python", video_count=1, fields=VideoFields())
        vid = YouTubeVideoResult(
            video_id="vid_1",
            title="Python Basics",
            channel="CodeLab",
            views=5000,
            transcript_available=True,
        )
        res = YouTubeResearchResult(research_request=req, videos=[vid])
        analysis = ResourceAnalysis(
            evaluations=[
                ResourceEvaluation(
                    rank=1,
                    video_id="vid_1",
                    title="Python Basics",
                    relevance_score=9.0,
                    educational_quality_score=9.0,
                    coverage_score=8.5,
                    overall_score=8.8,
                    beginner_friendly=True,
                    concepts_covered=["Variables", "Loops"],
                    strengths=["Clear examples"],
                    weaknesses=["Short"],
                    recommendation_reason="Great starter video",
                )
            ],
            ranking_summary="Top pick",
        )

        merged = build_final_report_context(res, analysis)
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["rank"], 1)
        self.assertEqual(merged[0]["channel"], "CodeLab")

        formatted = format_final_report_context(merged)
        self.assertIn("Python Basics", formatted)
        self.assertIn("Rank:\n1", formatted)
        self.assertIn("Great starter video", formatted)


@pytest.mark.anyio
async def test_final_report_agent_rejects_empty_query(sample_research_result, sample_resource_analysis):
    with pytest.raises(ValueError, match="User query cannot be empty"):
        await final_report_agent("", sample_research_result, sample_resource_analysis)


@pytest.mark.anyio
async def test_final_report_agent_rejects_empty_evaluations(sample_research_result):
    empty_analysis = ResourceAnalysis(evaluations=[], ranking_summary="")
    with pytest.raises(ValueError, match="evaluations cannot be empty"):
        await final_report_agent("FastAPI", sample_research_result, empty_analysis)


@pytest.mark.anyio
async def test_final_report_agent_reconciles_metadata_and_oembed(
    sample_research_result, sample_resource_analysis, sample_video_result
):
    """Agent 3 reconciles missing title/url/metrics from Agent 1 and falls back to oEmbed if needed."""
    llm_report = FinalReport(
        research_question="FastAPI",
        executive_summary="Summary text",
        recommended_resources=[
            FinalReportResource(
                rank=1,
                video_id=sample_video_result.video_id,
                title="",
                url="",
                channel=None,
                relevance_score=9.2,
                educational_quality_score=9.0,
                coverage_score=8.8,
                overall_score=9.0,
                beginner_friendly=True,
                recommendation_reason="Best structured FastAPI walkthrough.",
            )
        ],
        learning_path=["Step 1"],
        key_topics=["FastAPI"],
        methodology="Multi-agent RAG",
        limitations=["None"],
        conclusion="Start with rank 1.",
    )

    mock_report_llm = MagicMock()
    mock_report_llm.invoke.return_value = llm_report

    with (
        patch("app.agents.youtube.final_report_agent.report_llm", mock_report_llm),
        patch("app.agents.youtube.final_report_agent.fetch_oembed_details", return_value={}),
    ):
        report = await final_report_agent("FastAPI", sample_research_result, sample_resource_analysis)

    rec = report.recommended_resources[0]
    assert rec.title == sample_video_result.title
    assert rec.url == sample_video_result.url
    assert rec.channel == sample_video_result.channel
    assert rec.views == sample_video_result.views
    assert rec.transcript_available is True
