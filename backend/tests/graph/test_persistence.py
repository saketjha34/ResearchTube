"""
Unit tests for YouTubeGraphPersistence (app/graph/youtube/persistence.py).
"""

from datetime import datetime, timezone
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.graph.youtube.persistence import YouTubeGraphPersistence, _parse_published_at
from app.schema.youtube import FinalReport


def test_parse_published_at_handles_iso_and_invalid_inputs():
    dt = _parse_published_at("2026-03-06T10:00:00Z")
    assert isinstance(dt, datetime)
    assert dt.year == 2026
    assert _parse_published_at("not-a-date") is None
    assert _parse_published_at("") is None

    now = datetime.now(timezone.utc)
    assert _parse_published_at(now) is now


@pytest.mark.anyio
async def test_create_research_run_adds_and_flushes(mock_async_session):
    mock_async_session.add = MagicMock()
    repo = YouTubeGraphPersistence()
    user_id = uuid4()

    run = await repo.create_research_run(
        session=mock_async_session,
        user_query="Learn LangGraph",
        video_count=3,
        user_id=user_id,
    )

    assert run.user_query == "Learn LangGraph"
    assert run.video_count == 3
    assert run.status == "planning"
    mock_async_session.add.assert_called_once_with(run)
    mock_async_session.flush.assert_awaited_once()


@pytest.mark.anyio
async def test_update_research_run_status_sets_completed_at_and_error(mock_async_session, sample_run_id):
    mock_run = MagicMock()
    mock_run.status = "planning"
    mock_run.completed_at = None
    mock_run.error_message = None

    exec_result = MagicMock()
    exec_result.scalar_one_or_none.return_value = mock_run
    mock_async_session.execute.return_value = exec_result

    repo = YouTubeGraphPersistence()
    await repo.update_research_run_status(
        session=mock_async_session,
        run_id=sample_run_id,
        status="failed",
        error="Timeout",
    )

    assert mock_run.status == "failed"
    assert mock_run.error_message == "Timeout"
    assert mock_run.completed_at is not None
    mock_async_session.flush.assert_awaited_once()


@pytest.mark.anyio
async def test_persist_videos_upserts_and_returns_id_map(
    mock_async_session, sample_video_result, sample_run_id
):
    mock_async_session.add = MagicMock()
    existing_db_video = MagicMock()
    existing_db_video.id = uuid4()
    existing_db_video.title = "Old Title"

    exec_result = MagicMock()
    exec_result.scalar_one_or_none.return_value = existing_db_video
    mock_async_session.execute.return_value = exec_result

    repo = YouTubeGraphPersistence()
    vid_map = await repo.persist_videos(
        session=mock_async_session,
        research_run_id=sample_run_id,
        videos=[sample_video_result],
    )

    assert vid_map == {sample_video_result.video_id: existing_db_video.id}
    assert existing_db_video.title == sample_video_result.title
    mock_async_session.add.assert_called_once()  # ResearchVideo association added
    assert mock_async_session.flush.await_count >= 1


@pytest.mark.anyio
async def test_persist_analysis_skips_missing_uuid_and_saves_ranking(
    mock_async_session, sample_resource_analysis, sample_video_result, sample_run_id
):
    mock_async_session.add = MagicMock()
    repo = YouTubeGraphPersistence()

    # Empty map -> evaluation skipped, only ResourceRanking added
    await repo.persist_analysis(
        session=mock_async_session,
        research_run_id=sample_run_id,
        analysis=sample_resource_analysis,
        video_id_map={},
    )
    assert mock_async_session.add.call_count == 1

    mock_async_session.add.reset_mock()
    await repo.persist_analysis(
        session=mock_async_session,
        research_run_id=sample_run_id,
        analysis=sample_resource_analysis,
        video_id_map={sample_video_result.video_id: uuid4()},
    )
    # 1 ResourceEvaluation + 1 ResourceRanking
    assert mock_async_session.add.call_count == 2
    mock_async_session.flush.assert_awaited()


@pytest.mark.anyio
async def test_persist_final_report_serializes_json_fields(mock_async_session, sample_run_id):
    mock_async_session.add = MagicMock()
    repo = YouTubeGraphPersistence()
    report = FinalReport(
        research_question="FastAPI",
        executive_summary="Exec summary",
        recommended_resources=[],
        learning_path=["Step 1", "Step 2"],
        key_topics=["FastAPI", "Async"],
        methodology="RAG",
        limitations=["None"],
        conclusion="Great",
    )

    await repo.persist_final_report(
        session=mock_async_session,
        research_run_id=sample_run_id,
        report=report,
    )

    mock_async_session.add.assert_called_once()
    saved_row = mock_async_session.add.call_args[0][0]
    assert saved_row.research_run_id == sample_run_id
    assert '"Step 1"' in saved_row.learning_path
    mock_async_session.flush.assert_awaited_once()
