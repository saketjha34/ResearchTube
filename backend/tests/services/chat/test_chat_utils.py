"""Unit tests for app.services.chat.chat_utils."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.services.chat.chat_utils import (
    assert_run_accessible,
    build_scope_description,
    get_session_or_404,
    is_conversational_query,
    is_video_overview_query,
    load_session_history,
    resolve_and_assert_video,
    retrieve_chat_context,
)


def test_is_conversational_and_overview_queries():
    assert is_conversational_query("hello!") is True
    assert is_conversational_query("   ") is True
    assert is_conversational_query("thanks so much") is True
    assert is_conversational_query("explain gradient descent in detail") is False
    assert is_conversational_query("hello how are you doing today my friend in this course") is False

    assert is_video_overview_query("Please summarize this video") is True
    assert is_video_overview_query("What is this video about?") is True
    assert is_video_overview_query("How does Adam optimizer work?") is False


@pytest.mark.anyio
async def test_get_session_or_404(mock_async_session):
    chat_session = SimpleNamespace(id=uuid4())
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = chat_session
    mock_async_session.execute.return_value = mock_result

    found = await get_session_or_404(mock_async_session, chat_session.id, uuid4())
    assert found is chat_session

    mock_result.scalar_one_or_none.return_value = None
    with pytest.raises(HTTPException) as exc:
        await get_session_or_404(mock_async_session, uuid4(), uuid4())
    assert exc.value.status_code == 404


@pytest.mark.anyio
async def test_load_session_history_reverses_desc_rows(mock_async_session):
    newest = SimpleNamespace(role=SimpleNamespace(value="assistant"), content="second")
    oldest = SimpleNamespace(role="user", content="first")
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [newest, oldest]
    mock_async_session.execute.return_value = mock_result

    history = await load_session_history(mock_async_session, uuid4(), limit=10)
    assert history == [
        {"role": "user", "content": "first"},
        {"role": "assistant", "content": "second"},
    ]


@pytest.mark.anyio
async def test_resolve_and_assert_video_and_run_accessible(mock_async_session):
    vid_uuid = uuid4()
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = vid_uuid
    mock_async_session.execute.return_value = mock_result

    assert await resolve_and_assert_video(mock_async_session, vid_uuid, uuid4()) == vid_uuid
    assert await resolve_and_assert_video(mock_async_session, str(vid_uuid), uuid4()) == vid_uuid
    assert await resolve_and_assert_video(mock_async_session, "dQw4w9WgXcQ", uuid4()) == vid_uuid

    mock_result.scalar_one_or_none.return_value = None
    with pytest.raises(HTTPException) as exc:
        await resolve_and_assert_video(mock_async_session, "missing", uuid4())
    assert exc.value.status_code == 403

    mock_result.scalar_one_or_none.return_value = uuid4()
    await assert_run_accessible(mock_async_session, uuid4(), uuid4())

    mock_result.scalar_one_or_none.return_value = None
    with pytest.raises(HTTPException) as exc_run:
        await assert_run_accessible(mock_async_session, uuid4(), uuid4())
    assert exc_run.value.status_code == 403


@pytest.mark.anyio
async def test_build_scope_description_variants(mock_async_session):
    vid_id = uuid4()
    mock_async_session.get = AsyncMock(
        return_value=SimpleNamespace(title="FastAPI Intro", channel="Tech", description="Great course")
    )
    desc_video = await build_scope_description(
        mock_async_session, SimpleNamespace(scope_mode="video", video_id=vid_id, research_run_id=None)
    )
    assert "FastAPI Intro" in desc_video
    assert "Tech" in desc_video

    mock_async_session.get = AsyncMock(return_value=None)
    assert (
        await build_scope_description(
            mock_async_session, SimpleNamespace(scope_mode="video", video_id=vid_id, research_run_id=None)
        )
        == "Scoped to a specific video."
    )

    assert (
        await build_scope_description(
            mock_async_session, SimpleNamespace(scope_mode="all", video_id=None, research_run_id=None)
        )
        == "Scoped to all researched videos in your library."
    )

    run_id = uuid4()
    desc_run = await build_scope_description(
        mock_async_session, SimpleNamespace(scope_mode="none", video_id=None, research_run_id=run_id)
    )
    assert f"Scoped to research run {str(run_id)[:8]}" in desc_run

    assert (
        await build_scope_description(
            mock_async_session, SimpleNamespace(scope_mode="none", video_id=None, research_run_id=None)
        )
        is None
    )


@pytest.mark.anyio
async def test_retrieve_chat_context_skips_conversational_and_filters_chunks(mock_async_session):
    mock_retriever = MagicMock()
    mock_retriever.similarity_search = AsyncMock()

    chunks, sources = await retrieve_chat_context(
        mock_async_session, "hello!", retriever=mock_retriever
    )
    assert chunks == []
    assert sources == []
    mock_retriever.similarity_search.assert_not_awaited()

    vid_id = uuid4()
    mock_async_session.get = AsyncMock(
        return_value=SimpleNamespace(title="Deep Learning", video_id="yt123")
    )
    mock_retriever.similarity_search.return_value = [
        {"chunk_id": "c1", "video_id": str(vid_id), "text": "below threshold", "similarity": 0.25},
        {"chunk_id": "c2", "video_id": str(vid_id), "text": "good chunk 1", "similarity": 0.85, "start_time": 12.7, "end_time": 20.0},
        {"chunk_id": "c3", "video_id": str(vid_id), "text": "good chunk 2", "similarity": 0.72, "start_time": None, "end_time": None},
        {"chunk_id": "c4", "video_id": str(vid_id), "text": "extra chunk capped", "similarity": 0.65},
    ]

    chunks, sources = await retrieve_chat_context(
        mock_async_session, "explain transformers", video_id=vid_id, retriever=mock_retriever
    )
    assert len(chunks) == 2
    assert [c["chunk_id"] for c in chunks] == ["c2", "c3"]
    assert sources[0]["url"] == "https://www.youtube.com/watch?v=yt123&t=12s"
    assert sources[1]["url"] == "https://www.youtube.com/watch?v=yt123"


@pytest.mark.anyio
async def test_retrieve_chat_context_video_overview_fallback(mock_async_session):
    vid_id = uuid4()
    mock_retriever = MagicMock()
    mock_retriever.similarity_search = AsyncMock(side_effect=RuntimeError("pgvector error"))

    fallback_chunk = SimpleNamespace(
        id=uuid4(),
        video_id=vid_id,
        chunk_index=0,
        text="Opening transcript text",
        language="en",
        start_time=0.0,
        end_time=15.0,
    )
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [fallback_chunk]
    mock_async_session.execute.return_value = mock_result
    mock_async_session.get = AsyncMock(
        return_value=SimpleNamespace(title="Intro Video", video_id="ytIntro")
    )

    chunks, sources = await retrieve_chat_context(
        mock_async_session,
        "summarize this video",
        video_id=vid_id,
        retriever=mock_retriever,
    )
    assert len(chunks) == 1
    assert chunks[0]["similarity"] == 0.50
    assert sources[0]["title"] == "Intro Video"
