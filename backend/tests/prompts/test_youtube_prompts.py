"""
Unit tests for YouTube research prompt templates (app/prompts/youtube.py).
"""

import pytest

from app.prompts.youtube import (
    ContextAnalysisPromptTemplate,
    FinalReportPromptTemplate,
    PlanYouTubeResearchPromptTemplate,
    context_analysis_template,
    final_report_template,
    plan_research_template,
)


def test_plan_research_prompt_render_and_format():
    rendered = plan_research_template.render(user_query="FastAPI async", num_videos=3)
    formatted = PlanYouTubeResearchPromptTemplate().format(user_query="FastAPI async", num_videos=3)

    assert "FastAPI async" in rendered
    assert "3" in rendered
    assert rendered == formatted


def test_context_analysis_prompt_render_and_format():
    rendered = context_analysis_template.render(
        user_query="Docker networking",
        context_text="VIDEO: Docker Deep Dive",
    )
    formatted = ContextAnalysisPromptTemplate().format(
        user_query="Docker networking",
        context_text="VIDEO: Docker Deep Dive",
    )

    assert "Docker networking" in rendered
    assert "VIDEO: Docker Deep Dive" in rendered
    assert rendered == formatted


def test_final_report_prompt_render_and_format():
    rendered = final_report_template.render(
        user_query="Kubernetes basics",
        context_text="RANK #1: K8s Full Course",
    )
    formatted = FinalReportPromptTemplate().format(
        user_query="Kubernetes basics",
        context_text="RANK #1: K8s Full Course",
    )

    assert "Kubernetes basics" in rendered
    assert "RANK #1: K8s Full Course" in rendered
    assert rendered == formatted


def test_youtube_prompts_validate_required_variables():
    with pytest.raises(ValueError, match="Missing required template variables"):
        plan_research_template.render(user_query="FastAPI", num_videos=None)  # type: ignore[arg-type]

    with pytest.raises(ValueError, match="Missing required template variables"):
        context_analysis_template.render(user_query="FastAPI", context_text=None)  # type: ignore[arg-type]
