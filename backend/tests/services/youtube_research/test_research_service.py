"""Unit tests for app.services.youtube_research.research_service."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.schema.youtube import FinalReport, ResearchAPIRequest
from app.services.youtube_research.research_service import youtube_research_service


def _one_or_none_result(item):
    res = MagicMock()
    res.scalar_one_or_none.return_value = item
    return res


@pytest.mark.anyio
async def test_run_pipeline_success(
    mock_async_session, sample_research_result, sample_resource_analysis
):
    user = SimpleNamespace(id=uuid4(), username="langsmith_test")
    run = SimpleNamespace(id=uuid4())
    payload = ResearchAPIRequest(query="FastAPI tutorial", video_count=2)

    final_report = FinalReport(
        research_question="How to learn FastAPI?",
        executive_summary="Summary",
        methodology="Semantic search and evaluation.",
        conclusion="Start with video 1.",
    )
    mock_graph = MagicMock()
    mock_graph.ainvoke = AsyncMock(
        return_value={
            "final_report": final_report,
            "research_result": sample_research_result,
            "analysis": sample_resource_analysis,
        }
    )

    with (
        patch(
            "app.services.youtube_research.research_service.create_research_run",
            new_callable=AsyncMock,
            return_value=run,
        ) as mock_create_run,
        patch(
            "app.services.youtube_research.research_service.create_research_graph",
            return_value=mock_graph,
        ),
    ):
        resp = await youtube_research_service.run_pipeline(mock_async_session, user, payload)

    assert resp.success is True
    assert resp.report.research_question == "How to learn FastAPI?"
    mock_create_run.assert_awaited_once()
    mock_async_session.commit.assert_awaited_once()
    graph_call = mock_graph.ainvoke.await_args
    assert graph_call.kwargs["config"]["metadata"]["user_id"] == str(user.id)
    assert graph_call.kwargs["config"]["metadata"]["username"] == "langsmith_test"
    assert graph_call.kwargs["config"]["run_name"] == "youtube_research.pipeline"


@pytest.mark.anyio
async def test_run_pipeline_create_and_graph_failures(mock_async_session):
    user = SimpleNamespace(id=uuid4())
    payload = ResearchAPIRequest(query="FastAPI tutorial", video_count=2)

    with patch(
        "app.services.youtube_research.research_service.create_research_run",
        new_callable=AsyncMock,
        side_effect=RuntimeError("db down"),
    ):
        with pytest.raises(HTTPException) as exc_create:
            await youtube_research_service.run_pipeline(mock_async_session, user, payload)
    assert exc_create.value.status_code == 500
    assert "Failed to create research run" in exc_create.value.detail

    run = SimpleNamespace(id=uuid4())
    mock_graph = MagicMock()
    mock_graph.ainvoke = AsyncMock(side_effect=RuntimeError("llm failed"))

    with (
        patch(
            "app.services.youtube_research.research_service.create_research_run",
            new_callable=AsyncMock,
            return_value=run,
        ),
        patch(
            "app.services.youtube_research.research_service.create_research_graph",
            return_value=mock_graph,
        ),
        patch(
            "app.services.youtube_research.research_service.update_research_run_status",
            new_callable=AsyncMock,
        ) as mock_update_status,
    ):
        with pytest.raises(HTTPException) as exc_graph:
            await youtube_research_service.run_pipeline(mock_async_session, user, payload)

    assert exc_graph.value.status_code == 500
    assert exc_graph.value.detail == "llm failed"
    mock_async_session.rollback.assert_awaited_once()
    mock_update_status.assert_awaited_once_with(
        session=mock_async_session,
        run_id=run.id,
        status="failed",
        error="llm failed",
    )


@pytest.mark.anyio
async def test_get_history_entry_and_shared_entry(mock_async_session):
    user = SimpleNamespace(id=uuid4())
    run_id = uuid4()
    run = SimpleNamespace(id=run_id)
    fake_entry = SimpleNamespace(run_id=str(run_id))

    mock_async_session.execute.return_value = _one_or_none_result(None)
    with pytest.raises(HTTPException) as exc_404:
        await youtube_research_service.get_history_entry(mock_async_session, run_id, user)
    assert exc_404.value.status_code == 404

    mock_async_session.execute.return_value = _one_or_none_result(run)
    with patch(
        "app.services.youtube_research.research_service.history_service.build_entry",
        new_callable=AsyncMock,
        return_value=fake_entry,
    ) as mock_build:
        res = await youtube_research_service.get_history_entry(mock_async_session, run_id, user)
        assert res is fake_entry

        shared = await youtube_research_service.get_shared_history_entry(mock_async_session, run_id)
        assert shared is fake_entry
        assert mock_build.await_count == 2

    mock_async_session.execute.return_value = _one_or_none_result(None)
    with pytest.raises(HTTPException) as exc_shared_404:
        await youtube_research_service.get_shared_history_entry(mock_async_session, run_id)
    assert exc_shared_404.value.status_code == 404


@pytest.mark.anyio
async def test_delete_rename_and_share_history_entry(mock_async_session):
    user = SimpleNamespace(id=uuid4())
    run = SimpleNamespace(id=uuid4(), user_query="Old", is_public=False)
    mock_async_session.delete = AsyncMock()

    # 404 checks
    mock_async_session.execute.return_value = _one_or_none_result(None)
    for coro in [
        youtube_research_service.delete_history_entry(mock_async_session, run.id, user),
        youtube_research_service.rename_history_entry(mock_async_session, run.id, user, "New"),
        youtube_research_service.share_history_entry(mock_async_session, run.id, user),
    ]:
        with pytest.raises(HTTPException) as exc:
            await coro
        assert exc.value.status_code == 404

    # Success paths
    mock_async_session.execute.return_value = _one_or_none_result(run)
    del_res = await youtube_research_service.delete_history_entry(mock_async_session, run.id, user)
    assert del_res["success"] is True
    mock_async_session.delete.assert_awaited_once_with(run)

    ren_res = await youtube_research_service.rename_history_entry(mock_async_session, run.id, user, "New Query")
    assert ren_res["success"] is True
    assert run.user_query == "New Query"

    share_res = await youtube_research_service.share_history_entry(mock_async_session, run.id, user)
    assert share_res["is_public"] is True
    assert run.is_public is True

    # Commit error triggers rollback + 500
    mock_async_session.commit.side_effect = RuntimeError("commit failed")
    with pytest.raises(HTTPException) as exc_500:
        await youtube_research_service.rename_history_entry(mock_async_session, run.id, user, "Fail")
    assert exc_500.value.status_code == 500
    mock_async_session.rollback.assert_awaited()


@pytest.mark.anyio
async def test_pin_archive_and_get_user_history(mock_async_session):
    user = SimpleNamespace(id=uuid4())
    run = SimpleNamespace(id=uuid4(), is_pinned=False, is_archived=False)
    mock_async_session.execute.return_value = _one_or_none_result(run)

    pinned = await youtube_research_service.pin_history_entry(mock_async_session, run.id, user)
    assert pinned["is_pinned"] is True
    unpinned = await youtube_research_service.pin_history_entry(mock_async_session, run.id, user)
    assert unpinned["is_pinned"] is False

    archived = await youtube_research_service.archive_history_entry(mock_async_session, run.id, user)
    assert archived["is_archived"] is True
    unarchived = await youtube_research_service.archive_history_entry(mock_async_session, run.id, user)
    assert unarchived["is_archived"] is False

    with patch(
        "app.services.youtube_research.research_service.history_service.get_user_history",
        new_callable=AsyncMock,
        return_value="paginated",
    ) as mock_get_hist:
        res = await youtube_research_service.get_user_history(
            mock_async_session, user.id, page=2, page_size=10, archived=True
        )
    assert res == "paginated"
    mock_get_hist.assert_awaited_once_with(
        session=mock_async_session, user_id=user.id, page=2, page_size=10, archived=True
    )
