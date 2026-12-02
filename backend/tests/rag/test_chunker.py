"""
Unit tests for TextChunker and chunk_text (app/rag/chunker.py).
"""

import pytest

from app.rag.chunker import TextChunker, chunk_text


def test_chunker_validates_configuration():
    with pytest.raises(ValueError, match="chunk_size must be greater than 0"):
        TextChunker(chunk_size=0)

    with pytest.raises(ValueError, match="chunk_overlap cannot be negative"):
        TextChunker(chunk_size=100, chunk_overlap=-1)

    with pytest.raises(ValueError, match="chunk_overlap must be smaller than chunk_size"):
        TextChunker(chunk_size=100, chunk_overlap=100)


def test_chunker_returns_empty_for_blank_text():
    assert chunk_text("") == []
    assert chunk_text("   \n\t  ") == []


def test_chunker_splits_long_text_with_overlap():
    text = " ".join(f"word{i}" for i in range(60))
    chunks = chunk_text(text, chunk_size=100, chunk_overlap=20)

    assert len(chunks) > 1
    assert all(len(c) <= 100 for c in chunks)
