"""
Unit tests for top-level RAG ingestor wrapper (app/rag/ingestor.py).
"""

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from app.rag.ingestor import (
    __all__ as ingestor_all,
    ingest_transcripts,
    ingest_youtube_transcripts,
)


def test_ingestor_module_exports():
    assert set(ingestor_all) == {"ingest_youtube_transcripts", "ingest_transcripts"}
    assert ingest_transcripts is ingest_youtube_transcripts


@pytest.mark.anyio
async def test_ingest_transcripts_runs_via_top_level_wrapper(
    mock_async_session, sample_video_result, sample_run_id
):
    mock_async_session.add = MagicMock()
    embedder = MagicMock()
    embedder.embed_documents_async = AsyncMock(return_value=[[0.3] * 768])

    await ingest_transcripts(
        session=mock_async_session,
        research_run_id=sample_run_id,
        videos=[sample_video_result],
        video_id_map={sample_video_result.video_id: uuid4()},
        embedding_service=embedder,
    )

    embedder.embed_documents_async.assert_awaited_once()
    mock_async_session.add.assert_called_once()
    mock_async_session.flush.assert_awaited_once()
