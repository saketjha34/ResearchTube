"""
Pytest fixtures for ResearchTube backend tests (mounted inside Docker at /app/tests/conftest.py).
"""

import os
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

# Ensure backend root is on sys.path even if pytest is invoked from outside backend/
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Ensure Settings() can initialize even in isolated test environments without .env
_TEST_ENV_DEFAULTS = {
    "ENVIRONMENT": "dev",
    "DATABASE_URL": "postgresql+asyncpg://postgres:postgres@localhost:5432/youtube_research",
    "GEMINI_API_KEY": "test-gemini-key",
    "YOUTUBE_API_KEY": "test-youtube-key",
    "JWT_SECRET_KEY": "test-jwt-secret-key-at-least-32-chars",
    "GOOGLE_CLIENT_ID": "test-google-client-id",
    "GOOGLE_CLIENT_SECRET": "test-google-client-secret",
    "LANGSMITH_TRACING": "false",
}
for _key, _val in _TEST_ENV_DEFAULTS.items():
    os.environ.setdefault(_key, _val)

# Unit tests must never inherit live LangSmith tracing from backend/.env or the
# Docker Compose env_file. Besides preventing external network calls, this keeps
# mocked LangChain runnables independent of production callback configuration.
os.environ["LANGSMITH_TRACING"] = "false"


@pytest.fixture
def anyio_backend() -> str:
    """Use asyncio backend for @pytest.mark.anyio tests."""
    return "asyncio"


@pytest.fixture
def mock_async_session() -> MagicMock:
    """Return a mocked SQLAlchemy AsyncSession."""
    session = MagicMock()
    session.execute = AsyncMock()
    session.scalar = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.flush = AsyncMock()
    return session


@pytest.fixture
def sample_research_request():
    """Return a sample YouTubeResearchRequest."""
    from app.schema.youtube import VideoFields, YouTubeResearchRequest

    return YouTubeResearchRequest(
        topic="Python FastAPI tutorial",
        video_count=2,
        search_videos=True,
        get_details=True,
        get_transcript=True,
        fields=VideoFields(title=True, channel=True, views=True, transcript=True),
    )


@pytest.fixture
def sample_video_result():
    """Return a sample YouTubeVideoResult with transcript."""
    from app.schema.youtube import YouTubeVideoResult

    return YouTubeVideoResult(
        video_id="dQw4w9WgXcQ",
        title="FastAPI Full Course",
        description="Complete FastAPI tutorial",
        channel="TechChannel",
        url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        views=150000,
        likes=5000,
        comments=300,
        transcript="Welcome to FastAPI. Today we build async APIs.",
        transcript_available=True,
        transcript_language="en",
    )


@pytest.fixture
def sample_research_result(sample_research_request, sample_video_result):
    """Return a sample YouTubeResearchResult containing one video."""
    from app.schema.youtube import YouTubeResearchResult

    return YouTubeResearchResult(
        research_request=sample_research_request,
        videos=[sample_video_result],
    )


@pytest.fixture
def sample_resource_analysis(sample_video_result):
    """Return a sample Agent 2 ResourceAnalysis."""
    from app.schema.youtube import ResourceAnalysis, ResourceEvaluation

    return ResourceAnalysis(
        evaluations=[
            ResourceEvaluation(
                rank=1,
                video_id=sample_video_result.video_id,
                title=sample_video_result.title,
                relevance_score=9.2,
                educational_quality_score=9.0,
                coverage_score=8.8,
                overall_score=9.0,
                beginner_friendly=True,
                concepts_covered=["FastAPI", "Async I/O"],
                strengths=["Clear explanations"],
                weaknesses=["Could cover deployment"],
                recommendation_reason="Best structured FastAPI walkthrough.",
            )
        ],
        ranking_summary="Top resource for learning FastAPI.",
    )


@pytest.fixture
def sample_run_id():
    """Return a UUID for test runs."""
    return uuid4()
