"""
Unit tests for YouTubeGraphNodes (app/graph/youtube/nodes.py).
"""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.graph.youtube.nodes import YouTubeGraphNodes, make_nodes
from app.schema.youtube import FinalReport


def _make_persistence_mock() -> MagicMock:
    persistence = MagicMock()
    persistence.update_research_run_status = AsyncMock()
    persistence.persist_videos = AsyncMock()
    persistence.persist_analysis = AsyncMock()
    persistence.persist_final_report = AsyncMock()
    return persistence


def test_make_nodes_returns_all_seven_node_callables(mock_async_session):
    nodes = make_nodes(mock_async_session)
    assert len(nodes) == 7
    assert "youtube_research" in nodes
    assert "persist_final_report" in nodes


@pytest.mark.anyio
async def test_youtube_research_node_updates_status_and_returns_result(
    mock_async_session, sample_research_result, sample_run_id
):
    persistence = _make_persistence_mock()
    nodes = YouTubeGraphNodes(session=mock_async_session, persistence=persistence)
    state = {"user_query": "FastAPI", "video_count": 2, "research_run_id": str(sample_run_id)}

    with patch(
        "app.graph.youtube.nodes.youtube_research_agent",
        new_callable=AsyncMock,
        return_value=sample_research_result,
    ) as mock_agent:
        delta = await nodes.youtube_research_node(state)

    assert delta == {"research_result": sample_research_result}
    persistence.update_research_run_status.assert_awaited_once_with(
        session=mock_async_session,
        run_id=sample_run_id,
        status="researching",
    )
    mock_agent.assert_awaited_once_with(user_query="FastAPI", num_videos=2)


@pytest.mark.anyio
async def test_youtube_research_node_failure_marks_run_failed(mock_async_session, sample_run_id):
    persistence = _make_persistence_mock()
    nodes = YouTubeGraphNodes(session=mock_async_session, persistence=persistence)
    state = {"user_query": "FastAPI", "video_count": 2, "research_run_id": str(sample_run_id)}

    with patch(
        "app.graph.youtube.nodes.youtube_research_agent",
        new_callable=AsyncMock,
        side_effect=RuntimeError("YouTube quota exceeded"),
    ):
        with pytest.raises(RuntimeError, match="YouTube quota exceeded"):
            await nodes.youtube_research_node(state)

    mock_async_session.rollback.assert_awaited_once()
    persistence.update_research_run_status.assert_any_await(
        session=mock_async_session,
        run_id=sample_run_id,
        status="failed",
        error="YouTube quota exceeded",
    )
    mock_async_session.commit.assert_awaited_once()


@pytest.mark.anyio
async def test_persist_research_node_maps_uuids_to_strings(
    mock_async_session, sample_research_result, sample_run_id
):
    vid_uuid = uuid4()
    persistence = _make_persistence_mock()
    persistence.persist_videos.return_value = {"dQw4w9WgXcQ": vid_uuid}
    nodes = YouTubeGraphNodes(session=mock_async_session, persistence=persistence)

    delta = await nodes.persist_research_node(
        {"research_run_id": str(sample_run_id), "research_result": sample_research_result}
    )

    assert delta == {"video_id_map": {"dQw4w9WgXcQ": str(vid_uuid)}}
    mock_async_session.commit.assert_awaited_once()


@pytest.mark.anyio
async def test_ingest_transcripts_node_updates_status_and_commits(
    mock_async_session, sample_research_result, sample_run_id
):
    vid_uuid = uuid4()
    persistence = _make_persistence_mock()
    nodes = YouTubeGraphNodes(session=mock_async_session, persistence=persistence)
    state = {
        "research_run_id": str(sample_run_id),
        "research_result": sample_research_result,
        "video_id_map": {"dQw4w9WgXcQ": str(vid_uuid)},
    }

    with patch("app.graph.youtube.nodes.ingest_transcripts", new_callable=AsyncMock) as mock_ingest:
        delta = await nodes.ingest_transcripts_node(state)

    assert delta == {}
    persistence.update_research_run_status.assert_awaited_once_with(
        session=mock_async_session,
        run_id=sample_run_id,
        status="ingesting",
    )
    mock_ingest.assert_awaited_once()
    mock_async_session.commit.assert_awaited_once()


@pytest.mark.anyio
async def test_context_analysis_and_persist_analysis_nodes(
    mock_async_session, sample_research_result, sample_resource_analysis, sample_run_id
):
    vid_uuid = uuid4()
    persistence = _make_persistence_mock()
    nodes = YouTubeGraphNodes(session=mock_async_session, persistence=persistence)
    state = {
        "research_run_id": str(sample_run_id),
        "user_query": "FastAPI",
        "research_result": sample_research_result,
        "video_id_map": {"dQw4w9WgXcQ": str(vid_uuid)},
    }

    with patch(
        "app.graph.youtube.nodes.context_analysis_agent",
        new_callable=AsyncMock,
        return_value=sample_resource_analysis,
    ):
        delta = await nodes.context_analysis_node(state)

    assert delta == {"analysis": sample_resource_analysis}

    state["analysis"] = sample_resource_analysis
    persist_delta = await nodes.persist_analysis_node(state)
    assert persist_delta == {}
    persistence.persist_analysis.assert_awaited_once()
    mock_async_session.commit.assert_awaited_once()


@pytest.mark.anyio
async def test_final_report_and_persist_final_report_nodes(
    mock_async_session, sample_research_result, sample_resource_analysis, sample_run_id
):
    persistence = _make_persistence_mock()
    nodes = YouTubeGraphNodes(session=mock_async_session, persistence=persistence)
    report = FinalReport(
        research_question="FastAPI",
        executive_summary="Summary",
        recommended_resources=[],
        learning_path=["Step 1"],
        key_topics=["FastAPI"],
        methodology="RAG",
        limitations=[],
        conclusion="Done",
    )
    state = {
        "research_run_id": str(sample_run_id),
        "user_query": "FastAPI",
        "research_result": sample_research_result,
        "analysis": sample_resource_analysis,
    }

    with patch(
        "app.graph.youtube.nodes.final_report_agent",
        new_callable=AsyncMock,
        return_value=report,
    ):
        delta = await nodes.final_report_node(state)

    assert delta == {"final_report": report}

    state["final_report"] = report
    persist_delta = await nodes.persist_final_report_node(state)
    assert persist_delta == {}
    persistence.persist_final_report.assert_awaited_once_with(
        session=mock_async_session,
        research_run_id=sample_run_id,
        report=report,
    )
    persistence.update_research_run_status.assert_any_await(
        session=mock_async_session,
        run_id=sample_run_id,
        status="completed",
    )
    mock_async_session.commit.assert_awaited_once()
