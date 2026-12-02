"""Unit tests for app.services.user_service."""

from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.services.user_service import get_user_stats, user_service


def _first_result(row):
    res = MagicMock()
    res.first.return_value = row
    return res


def _all_result(rows):
    res = MagicMock()
    res.all.return_value = rows
    return res


@pytest.mark.anyio
async def test_get_user_stats_aggregates_all_metrics(mock_async_session):
    user_id = uuid4()

    mock_async_session.execute.side_effect = [
        _first_result(SimpleNamespace(total=5, completed=4, failed=1)),
        _first_result(SimpleNamespace(unique_videos=6, total_views=12000)),
        _first_result(SimpleNamespace(rel=8.666, edu=9.124, cov=7.555, beginner=3)),
        _all_result([("TechChan", 4), ("CodeLab", 2)]),
        _all_result([('["FastAPI", "Async"]',), ("not-valid-json",), ('[" FastAPI ", "RAG"]',)]),
        _first_result(SimpleNamespace(total=4, pinned=1, shared=2, video_scoped=3)),
        _first_result(SimpleNamespace(total=10, user_msgs=5, ai_msgs=5, grounded_msgs=3)),
        _all_result([(None, "TechChan", 2), ("Async Guide", "CodeLab", 1)]),
        _all_result([("video", 3), (None, 1)]),
    ]
    mock_async_session.scalar.side_effect = [2.25, 3, 45.67, 120]

    stats = await user_service.get_user_stats(mock_async_session, user_id)

    assert stats.total_research_runs == 5
    assert stats.completed_research_runs == 4
    assert stats.failed_research_runs == 1
    assert stats.total_videos_analyzed == 6
    assert stats.total_views_analyzed == 12000
    assert stats.average_videos_per_run == 2.2
    assert stats.total_channels_discovered == 3
    assert stats.average_run_duration_seconds == 45.7
    assert stats.average_relevance_score == 8.67
    assert stats.average_educational_score == 9.12
    assert stats.average_coverage_score == 7.55
    assert stats.total_beginner_friendly_videos == 3
    assert stats.total_transcript_chunks == 120
    assert [(c.channel, c.count) for c in stats.top_channels] == [("TechChan", 4), ("CodeLab", 2)]
    assert stats.top_concepts[0].concept == "FastAPI"
    assert stats.top_concepts[0].count == 2
    assert stats.total_chat_sessions == 4
    assert stats.average_messages_per_session == 2.5
    assert stats.rag_grounding_rate == 60.0
    assert stats.top_discussed_videos[0].title == "Untitled Video"
    assert [(s.scope, s.count) for s in stats.chat_scope_distribution] == [("video", 3), ("none", 1)]


@pytest.mark.anyio
async def test_get_user_stats_empty_user_and_shim(mock_async_session):
    user_id = uuid4()

    mock_async_session.execute.side_effect = [
        _first_result(None),
        _first_result(SimpleNamespace(unique_videos=None, total_views=None)),
        _first_result(SimpleNamespace(rel=None, edu=None, cov=None, beginner=None)),
        _all_result([]),
        _all_result([]),
        _first_result(None),
        _first_result(None),
        _all_result([]),
        _all_result([]),
    ]
    mock_async_session.scalar.side_effect = [None, None, None, None]

    stats = await get_user_stats(mock_async_session, user_id)

    assert stats.total_research_runs == 0
    assert stats.total_videos_analyzed == 0
    assert stats.average_videos_per_run == 0.0
    assert stats.average_run_duration_seconds == 0.0
    assert stats.average_relevance_score == 0.0
    assert stats.average_messages_per_session == 0.0
    assert stats.rag_grounding_rate == 0.0
    assert stats.top_channels == []
    assert stats.top_concepts == []
    assert stats.top_discussed_videos == []
    assert stats.chat_scope_distribution == []
