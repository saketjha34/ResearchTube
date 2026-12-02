"""
Unit tests for YouTube transcript ingestor (app/rag/youtube/ingestor.py).
"""

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from app.rag.youtube.ingestor import ingest_youtube_transcripts
from app.schema.youtube import YouTubeVideoResult


@pytest.mark.anyio
async def test_ingest_skips_unavailable_empty_and_unmapped_videos(mock_async_session, sample_run_id):
    mock_async_session.add = MagicMock()
    embedder = MagicMock()
    embedder.embed_documents_async = AsyncMock()

    videos = [
        YouTubeVideoResult(video_id="no_tx", transcript_available=False, transcript="ignored"),
        YouTubeVideoResult(video_id="empty_tx", transcript_available=True, transcript="   "),
        YouTubeVideoResult(video_id="no_uuid", transcript_available=True, transcript="Valid text"),
    ]

    await ingest_youtube_transcripts(
        session=mock_async_session,
        research_run_id=sample_run_id,
        videos=videos,
        video_id_map={},
        embedding_service=embedder,
    )

    embedder.embed_documents_async.assert_not_awaited()
    mock_async_session.add.assert_not_called()


@pytest.mark.anyio
async def test_ingest_chunks_embeds_and_persists_transcript_chunks(
    mock_async_session, sample_video_result, sample_run_id
):
    mock_async_session.add = MagicMock()
    embedder = MagicMock()
    embedder.embed_documents_async = AsyncMock(return_value=[[0.1] * 768])
    db_vid_uuid = uuid4()

    await ingest_youtube_transcripts(
        session=mock_async_session,
        research_run_id=sample_run_id,
        videos=[sample_video_result],
        video_id_map={sample_video_result.video_id: db_vid_uuid},
        chunk_size=500,
        chunk_overlap=50,
        embedding_service=embedder,
    )

    embedder.embed_documents_async.assert_awaited_once()
    mock_async_session.add.assert_called_once()
    added_chunk = mock_async_session.add.call_args[0][0]
    assert added_chunk.research_run_id == sample_run_id
    assert added_chunk.video_id == db_vid_uuid
    assert added_chunk.chunk_index == 0
    assert len(added_chunk.embedding) == 768
    mock_async_session.flush.assert_awaited_once()
