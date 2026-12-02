"""
Unit tests for ChatRAGPromptTemplate (app/prompts/chat.py).
"""

from unittest.mock import MagicMock

import pytest

from app.prompts.chat import ChatRAGPromptTemplate, chat_rag_template


def test_chat_rag_renders_with_chunks_history_and_web_results():
    chunk = MagicMock(
        text="pgvector supports cosine similarity.",
        video_title="Vector DBs Explained",
        video_id="abc123",
        start_time=45.0,
    )
    turn = MagicMock(role="user", content="What is pgvector?")

    rendered = chat_rag_template.render(
        user_message="How does cosine search work?",
        scope_description="Vector DBs Explained",
        context_chunks=[chunk],
        history=[turn],
        web_search_results="pgvector uses <=> for cosine distance.",
    )

    assert "How does cosine search work?" in rendered
    assert "pgvector supports cosine similarity." in rendered
    assert "What is pgvector?" in rendered
    assert "pgvector uses <=> for cosine distance." in rendered


def test_chat_rag_format_matches_render():
    tpl = ChatRAGPromptTemplate()
    assert tpl.format(user_message="Explain RAG") == tpl.render(user_message="Explain RAG")


def test_chat_rag_requires_user_message():
    tpl = ChatRAGPromptTemplate()
    with pytest.raises(ValueError, match="Missing required template variables"):
        tpl.render(user_message=None)  # type: ignore[arg-type]
