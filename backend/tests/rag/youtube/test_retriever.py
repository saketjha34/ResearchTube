"""
Unit tests for YouTubeTranscriptRetriever (app/rag/youtube/retriever.py).
"""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.rag.youtube.retriever import YouTubeTranscriptRetriever, _trace_result_preview


def test_trace_result_preview_contains_ranked_evidence_and_bounds_text():
    preview = _trace_result_preview([{
        "chunk_id": "chunk-1",
        "video_id": "video-1",
        "chunk_index": 4,
        "text": "x" * 1_100,
        "similarity": 0.91,
        "dense_rank": 1,
        "bm25_rank": 2,
        "bm25_score": 0.7,
        "rrf_score": 0.03,
    }])

    assert preview[0]["chunk_id"] == "chunk-1"
    assert preview[0]["similarity"] == 0.91
    assert preview[0]["dense_rank"] == 1
    assert preview[0]["bm25_rank"] == 2
    assert len(preview[0]["text"]) == 1_000
    assert preview[0]["text_truncated"] is True


@pytest.mark.anyio
async def test_dense_search_validates_inputs_and_computes_similarity(mock_async_session):
    embedder = MagicMock()
    embedder.embed_text_async = AsyncMock(return_value=[0.1] * 768)
    retriever = YouTubeTranscriptRetriever(embedding_service=embedder)

    with pytest.raises(ValueError, match="Query cannot be empty"):
        await retriever.dense_search(mock_async_session, "")
    with pytest.raises(ValueError, match="top_k must be greater than 0"):
        await retriever.dense_search(mock_async_session, "fastapi", top_k=0)

    chunk = MagicMock(
        id=uuid4(),
        video_id=uuid4(),
        chunk_index=0,
        text="FastAPI uses Pydantic.",
        language="en",
        start_time=10.0,
        end_time=20.0,
    )
    exec_res = MagicMock()
    exec_res.all.return_value = [(chunk, 0.15)]
    mock_async_session.execute.return_value = exec_res

    results = await retriever.dense_search(mock_async_session, "FastAPI", top_k=5)
    assert len(results) == 1
    assert results[0]["similarity"] == pytest.approx(0.85)
    assert results[0]["dense_rank"] == 1


@pytest.mark.anyio
async def test_bm25_search_empty_query_and_ranked_results(mock_async_session):
    retriever = YouTubeTranscriptRetriever(embedding_service=MagicMock())
    assert await retriever.bm25_search(mock_async_session, "   ") == []

    chunk = MagicMock(
        id=uuid4(),
        video_id=uuid4(),
        chunk_index=1,
        text="docker compose up --build",
        language="en",
        start_time=None,
        end_time=None,
    )
    exec_res = MagicMock()
    exec_res.all.return_value = [(chunk, 0.42)]
    mock_async_session.execute.return_value = exec_res

    results = await retriever.bm25_search(mock_async_session, "docker compose", top_k=5)
    assert len(results) == 1
    assert results[0]["bm25_rank"] == 1
    assert results[0]["bm25_score"] == pytest.approx(0.42)


@pytest.mark.anyio
async def test_hybrid_search_fuses_dense_and_bm25_with_rrf(mock_async_session):
    retriever = YouTubeTranscriptRetriever(embedding_service=MagicMock())
    vid_id = str(uuid4())

    dense_hits = [
        {"chunk_id": "c1", "video_id": vid_id, "chunk_index": 0, "text": "semantic", "similarity": 0.80, "dense_rank": 1},
        {"chunk_id": "c2", "video_id": vid_id, "chunk_index": 1, "text": "both", "similarity": 0.75, "dense_rank": 2},
    ]
    bm25_hits = [
        {"chunk_id": "c2", "video_id": vid_id, "chunk_index": 1, "text": "both", "bm25_rank": 1, "bm25_score": 0.9},
        {"chunk_id": "c3", "video_id": vid_id, "chunk_index": 2, "text": "lexical", "bm25_rank": 2, "bm25_score": 0.5},
    ]

    with (
        patch.object(retriever, "dense_search", new_callable=AsyncMock, return_value=dense_hits),
        patch.object(retriever, "bm25_search", new_callable=AsyncMock, return_value=bm25_hits),
    ):
        fused = await retriever.hybrid_search(mock_async_session, "test query", top_k=3)

    # c2 appears in both (rank 2 + rank 1) so it must outrank c1 and c3
    assert fused[0]["chunk_id"] == "c2"
    assert fused[0]["dense_rank"] == 2
    assert fused[0]["bm25_rank"] == 1
    assert 0.0 <= fused[0]["similarity"] <= 1.0


@pytest.mark.anyio
async def test_similarity_search_falls_back_to_dense_if_hybrid_fails(mock_async_session):
    retriever = YouTubeTranscriptRetriever(embedding_service=MagicMock())
    dense_only = [{"chunk_id": "c1", "similarity": 0.88}]

    with (
        patch.object(retriever, "hybrid_search", new_callable=AsyncMock, side_effect=RuntimeError("FTS error")),
        patch.object(retriever, "dense_search", new_callable=AsyncMock, return_value=dense_only) as mock_dense,
    ):
        res = await retriever.similarity_search(mock_async_session, "query", top_k=5)

    assert res == dense_only
    mock_dense.assert_awaited_once()
