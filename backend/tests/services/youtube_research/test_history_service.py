"""Unit tests for app.services.youtube_research.history_service."""

import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.schema.history import HistoryEntry
from app.services.youtube_research.history_service import (
    _build_entry,
    get_user_history,
    history_service,
)


def _scalars_result(items):
    res = MagicMock()
    res.scalars.return_value.all.return_value = items
    return res


def _one_or_none_result(item):
    res = MagicMock()
    res.scalar_one_or_none.return_value = item
    return res


@pytest.mark.anyio
async def test_build_entry_assembles_videos_evaluations_report_and_ranking(mock_async_session):
    now = datetime.now(timezone.utc)
    run = SimpleNamespace(
        id=uuid4(),
        user_query="Learn FastAPI",
        status="completed",
        is_public=False,
        is_pinned=True,
        is_archived=False,
        video_count=2,
        created_at=now,
        completed_at=now,
    )

    vid1_uuid = uuid4()
    vid2_uuid = uuid4()

    rv1 = SimpleNamespace(video_id=vid1_uuid, position=1, transcript_available=True, transcript_language="en")
    rv2 = SimpleNamespace(video_id=vid2_uuid, position=2, transcript_available=False, transcript_language=None)

    yt1 = SimpleNamespace(
        id=vid1_uuid,
        video_id="yt_111",
        title="FastAPI Crash Course",
        url="https://www.youtube.com/watch?v=yt_111",
        channel="TechChan",
        description="DB description",
        published_at=now,
        views=5000,
        likes=300,
        comments=25,
    )
    yt2 = SimpleNamespace(
        id=vid2_uuid,
        video_id="yt_222",
        title="Unranked Video",
        url="https://www.youtube.com/watch?v=yt_222",
        channel="OtherChan",
        description=None,
        published_at=None,
        views=100,
        likes=5,
        comments=0,
    )

    ev1 = SimpleNamespace(
        video_id=vid1_uuid,
        rank=1,
        relevance_score=9.5,
        educational_quality_score=9.0,
        coverage_score=8.5,
        overall_score=9.0,
        beginner_friendly=True,
        recommendation_reason="Great walkthrough",
        concepts_covered='["FastAPI", "Pydantic"]',
        strengths='["Clear"]',
        weaknesses='["Short"]',
    )

    report = SimpleNamespace(
        research_question="How to learn FastAPI?",
        executive_summary="Summary text",
        conclusion="Start with yt_111.",
        methodology="Semantic search + ranking",
        learning_path='["Step 1", "Step 2"]',
        key_topics='["Routing", "DI"]',
        limitations='["English only"]',
        recommended_resources=json.dumps(
            [
                {
                    "rank": 1,
                    "video_id": "yt_111",
                    "title": "N/A",
                    "channel": "null",
                    "transcript": "Full transcript text",
                    "relevance_score": 9.5,
                    "educational_quality_score": 9.0,
                    "coverage_score": 8.5,
                    "overall_score": 9.0,
                    "beginner_friendly": True,
                    "recommendation_reason": "Great walkthrough",
                },
                "ignore-non-dict",
            ]
        ),
    )

    ranking = SimpleNamespace(ranking_summary="yt_111 is #1")

    mock_async_session.execute.side_effect = [
        _scalars_result([rv2, rv1]),
        _scalars_result([yt1, yt2]),
        _scalars_result([ev1]),
        _one_or_none_result(report),
        _one_or_none_result(ranking),
    ]

    entry = await history_service.build_entry(mock_async_session, run)

    assert entry.run_id == str(run.id)
    assert entry.is_pinned is True
    assert entry.ranking_summary == "yt_111 is #1"
    assert entry.learning_path == ["Step 1", "Step 2"]
    # Ranked video comes before unranked video
    assert [v.video_id for v in entry.videos] == ["yt_111", "yt_222"]
    assert entry.videos[0].transcript == "Full transcript text"
    assert len(entry.analysis_evaluations) == 1
    assert len(entry.recommended_resources) == 1
    # "N/A" and "null" fell back to DB YouTubeVideo fields
    rec = entry.recommended_resources[0]
    assert rec.title == "FastAPI Crash Course"
    assert rec.channel == "TechChan"
    assert rec.views == 5000
    assert rec.transcript_available is True


@pytest.mark.anyio
async def test_build_entry_without_report_or_ranking(mock_async_session):
    now = datetime.now(timezone.utc)
    run = SimpleNamespace(
        id=uuid4(),
        user_query="Empty run",
        status="failed",
        is_public=False,
        video_count=0,
        created_at=now,
        completed_at=None,
    )

    mock_async_session.execute.side_effect = [
        _scalars_result([]),
        _scalars_result([]),
        _scalars_result([]),
        _one_or_none_result(None),
        _one_or_none_result(None),
    ]

    entry = await _build_entry(mock_async_session, run)
    assert entry.videos == []
    assert entry.recommended_resources == []
    assert entry.executive_summary is None
    assert entry.ranking_summary is None


@pytest.mark.anyio
async def test_get_user_history_paginated_and_shim(mock_async_session):
    user_id = uuid4()
    run = SimpleNamespace(id=uuid4())

    count_res = MagicMock()
    count_res.scalar_one.return_value = 3
    runs_res = _scalars_result([run])
    mock_async_session.execute.side_effect = [count_res, runs_res]

    fake_entry = HistoryEntry(
        run_id=str(run.id),
        query="FastAPI",
        status="completed",
        is_public=False,
        video_count=0,
        created_at=datetime.now(timezone.utc),
    )
    with patch.object(
        history_service,
        "build_entry",
        new_callable=AsyncMock,
        return_value=fake_entry,
    ):
        resp = await get_user_history(mock_async_session, user_id, page=2, page_size=1, archived=False)

    assert resp.total == 3
    assert resp.page == 2
    assert resp.page_size == 1
    assert len(resp.items) == 1
