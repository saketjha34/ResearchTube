"""
Unit tests for Embedding Services (app/rag/embeddings.py).
"""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.rag.embeddings import (
    DualEmbeddingService,
    GeminiEmbeddingService,
    OpenAIEmbeddingService,
    _embedding_input_preview,
    _embedding_output_preview,
)


def test_embedding_trace_previews_include_text_and_numeric_values():
    inputs = _embedding_input_preview(["first chunk", "second chunk"])
    outputs = _embedding_output_preview(
        [[0.123456789] * 768, [0.2] * 768], "embed_documents"
    )

    assert inputs["texts_preview"] == ["first chunk", "second chunk"]
    assert outputs["item_count"] == 2
    assert outputs["dimension"] == 768
    assert len(outputs["values_preview"]) == 2
    assert len(outputs["values_preview"][0]) == 12
    assert outputs["values_preview"][0][0] == 0.123457


def test_gemini_embedding_validates_empty_and_dimension():
    mock_embed = MagicMock()
    mock_embed.embed_query.return_value = [0.1] * 512  # wrong dim

    with patch("app.rag.embeddings.GoogleGenerativeAIEmbeddings", return_value=mock_embed):
        svc = GeminiEmbeddingService(dimension=768)
        with pytest.raises(ValueError, match="Cannot embed empty text"):
            svc.embed_text("")
        with pytest.raises(ValueError, match="Expected 768 dimensions, got 512"):
            svc.embed_text("hello")


def test_openai_embedding_requires_api_key():
    fake_settings = SimpleNamespace(OPENAI_EMBEDDING_MODEL="text-embedding-3-small", OPENAI_API_KEY=None)
    with patch("app.rag.embeddings.settings", fake_settings):
        with pytest.raises(ValueError, match="OPENAI_API_KEY is not set"):
            OpenAIEmbeddingService()


def test_dual_embedding_uses_openai_primary_and_falls_back_to_gemini():
    fake_settings = SimpleNamespace(
        OPENAI_EMBEDDING_MODEL="text-embedding-3-small",
        EMBEDDING_MODEL="gemini-embedding-001",
        EMBEDDING_PROVIDER="openai",
        OPENAI_API_KEY="sk-test",
    )
    mock_openai = MagicMock()
    mock_gemini = MagicMock()
    mock_openai.embed_text.return_value = [0.5] * 768
    mock_gemini.embed_text.return_value = [0.9] * 768

    with (
        patch("app.rag.embeddings.settings", fake_settings),
        patch("app.rag.embeddings.OpenAIEmbeddingService", return_value=mock_openai),
        patch("app.rag.embeddings.GeminiEmbeddingService", return_value=mock_gemini),
    ):
        dual = DualEmbeddingService()
        vec = dual.embed_text("query")
        assert vec == [0.5] * 768
        mock_gemini.embed_text.assert_not_called()

        # Primary fails -> falls back to Gemini
        mock_openai.embed_text.side_effect = RuntimeError("OpenAI timeout")
        fallback_vec = dual.embed_text("query")
        assert fallback_vec == [0.9] * 768


def test_dual_embedding_embed_documents_handles_empty_and_fallback():
    fake_settings = SimpleNamespace(
        OPENAI_EMBEDDING_MODEL="text-embedding-3-small",
        EMBEDDING_MODEL="gemini-embedding-001",
        EMBEDDING_PROVIDER="openai",
        OPENAI_API_KEY="sk-test",
    )
    mock_openai = MagicMock()
    mock_gemini = MagicMock()
    mock_openai.embed_documents.side_effect = RuntimeError("quota")
    mock_gemini.embed_documents.return_value = [[0.2] * 768]

    with (
        patch("app.rag.embeddings.settings", fake_settings),
        patch("app.rag.embeddings.OpenAIEmbeddingService", return_value=mock_openai),
        patch("app.rag.embeddings.GeminiEmbeddingService", return_value=mock_gemini),
    ):
        dual = DualEmbeddingService()
        assert dual.embed_documents([]) == []
        assert dual.embed_documents(["chunk 1"]) == [[0.2] * 768]
