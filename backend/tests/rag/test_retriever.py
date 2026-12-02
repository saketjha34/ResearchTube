"""
Unit tests for BaseVectorRetriever and retriever exports (app/rag/retriever.py).
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.rag.retriever import (
    BaseVectorRetriever,
    PGVectorRetriever,
    YouTubeTranscriptRetriever,
    __all__ as retriever_all,
)


def test_retriever_module_exports():
    assert set(retriever_all) == {
        "BaseVectorRetriever",
        "PGVectorRetriever",
        "YouTubeTranscriptRetriever",
    }
    assert PGVectorRetriever is YouTubeTranscriptRetriever


def test_youtube_retriever_implements_base_vector_retriever_protocol():
    retriever = YouTubeTranscriptRetriever(embedding_service=MagicMock())
    assert isinstance(retriever, BaseVectorRetriever)


def test_custom_retriever_protocol_conformance_and_rejection():
    class _ValidCustomRetriever:
        embedding_service = MagicMock()

        async def similarity_search(self, session, query, top_k=10, **kwargs):
            return []

    class _InvalidRetriever:
        pass

    assert isinstance(_ValidCustomRetriever(), BaseVectorRetriever)
    assert not isinstance(_InvalidRetriever(), BaseVectorRetriever)


@pytest.mark.anyio
async def test_base_vector_retriever_async_contract(mock_async_session):
    class _StubRetriever:
        embedding_service = MagicMock()
        similarity_search = AsyncMock(return_value=[{"chunk_id": "1", "similarity": 0.9}])

    stub = _StubRetriever()
    assert isinstance(stub, BaseVectorRetriever)
    results = await stub.similarity_search(mock_async_session, "test query", top_k=3)
    assert results == [{"chunk_id": "1", "similarity": 0.9}]
    stub.similarity_search.assert_awaited_once_with(mock_async_session, "test query", top_k=3)
