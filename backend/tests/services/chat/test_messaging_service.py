"""Unit tests for app.services.chat.messaging_service."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException
from langchain_core.messages import AIMessageChunk

from app.db.models.chat import ChatMessage
from app.schema.chat import SendMessageRequest
from app.services.chat.messaging_service import (
    MessagingService,
    _format_attachments,
    _normalize_content,
)


def _make_messaging_service():
    mock_llm = MagicMock()
    mock_tool_llm = MagicMock()
    mock_tool_llm.ainvoke = AsyncMock()
    mock_llm.bind_tools.return_value = mock_tool_llm
    mock_retriever = MagicMock()
    svc = MessagingService(llm=mock_llm, retriever=mock_retriever)
    return svc, mock_llm, mock_tool_llm


def _attach_msg_refresh(mock_db):
    async def _refresh(obj):
        if getattr(obj, "id", None) is None:
            obj.id = uuid4()
        if getattr(obj, "created_at", None) is None:
            obj.created_at = datetime.now(timezone.utc)

    mock_db.refresh = AsyncMock(side_effect=_refresh)


def test_normalize_content_and_format_attachments():
    assert _normalize_content("hello") == "hello"
    assert _normalize_content([{"text": "a"}, "b", {"other": 1}]) == "ab"
    assert _normalize_content(None) == ""

    assert _format_attachments([], []) == ""
    art_small = SimpleNamespace(filename="out.txt", size_bytes=512, data_url="data:text/plain;base64,QQ==")
    art_big = SimpleNamespace(filename="data.csv", size_bytes=2048, data_url="data:text/csv;base64,QQ==")
    md = _format_attachments(["data:image/png;base64,IMG"], [art_small, art_big])
    assert "Download out.txt" in md
    assert "(512 B)" in md
    assert "(2.0 KB)" in md
    assert "![Chart 1](data:image/png;base64,IMG)" in md


@pytest.mark.anyio
async def test_send_message_scope_switch_rag_and_web_search(mock_async_session):
    _attach_msg_refresh(mock_async_session)
    svc, _, mock_tool_llm = _make_messaging_service()
    user_id = uuid4()
    session_id = uuid4()
    resolved_vid = uuid4()

    chat_session = SimpleNamespace(
        id=session_id,
        scope_mode="none",
        video_id=None,
        research_run_id=None,
        is_archived=True,
        message_count=0,
    )
    mock_tool_llm.ainvoke.return_value = SimpleNamespace(content="Here is the answer.", tool_calls=[])

    with (
        patch("app.services.chat.messaging_service.get_session_or_404", new_callable=AsyncMock, return_value=chat_session),
        patch("app.services.chat.messaging_service.resolve_and_assert_video", new_callable=AsyncMock, return_value=resolved_vid),
        patch("app.services.chat.messaging_service.load_session_history", new_callable=AsyncMock, return_value=[]),
        patch(
            "app.services.chat.messaging_service.retrieve_chat_context",
            new_callable=AsyncMock,
            return_value=(
                [{"text": "ctx", "video_title": "V1", "start_time": 10.0}],
                [{"chunk_id": "c1", "index": 1, "source_type": "transcript", "title": "V1"}],
            ),
        ),
        patch("app.services.chat.messaging_service.build_scope_description", new_callable=AsyncMock, return_value="Scoped to V1"),
        patch(
            "app.services.chat.messaging_service.execute_web_search",
            new_callable=AsyncMock,
            return_value=("Web text", [{"index": 1, "url": "https://ex.com", "title": "Ex", "snippet": "Snip"}], "duckduckgo"),
        ),
    ):
        resp = await svc.send_message(
            mock_async_session,
            user_id,
            session_id,
            SendMessageRequest(message="Explain this", scope_mode="video", video_id="yt1", web_search=True),
        )

    assert chat_session.is_archived is False
    assert chat_session.scope_mode == "video"
    assert chat_session.video_id == resolved_vid
    assert chat_session.message_count == 2
    assert resp.assistant_message.content == "Here is the answer."
    assert len(resp.assistant_message.sources) == 2


@pytest.mark.anyio
async def test_send_message_executes_python_and_cpp_tools(mock_async_session):
    _attach_msg_refresh(mock_async_session)
    svc, _, mock_tool_llm = _make_messaging_service()
    chat_session = SimpleNamespace(
        id=uuid4(),
        scope_mode="none",
        video_id=None,
        research_run_id=None,
        is_archived=False,
        message_count=0,
    )

    first_ai = SimpleNamespace(
        content="",
        tool_calls=[
            {"name": "execute_python_code", "args": {"code": "print(1)"}, "id": "call_py"},
            {"name": "execute_cpp_code", "args": {"code": "int main(){}", "stdin": ""}, "id": "call_cpp"},
        ],
    )
    second_ai = SimpleNamespace(content="Done computing.", tool_calls=[])
    mock_tool_llm.ainvoke.side_effect = [first_ai, second_ai]

    py_res = SimpleNamespace(images=["data:image/png;base64,ABC"], artifacts=[])
    cpp_res = SimpleNamespace(artifacts=[SimpleNamespace(filename="a.out", size_bytes=100, data_url="data:bin;base64,AA==")])

    with (
        patch("app.services.chat.messaging_service.get_session_or_404", new_callable=AsyncMock, return_value=chat_session),
        patch("app.services.chat.messaging_service.load_session_history", new_callable=AsyncMock, return_value=[]),
        patch("app.services.chat.messaging_service.build_scope_description", new_callable=AsyncMock, return_value=None),
        patch("app.services.chat.messaging_service.execute_python_code_async", new_callable=AsyncMock, return_value=("1", py_res)),
        patch("app.services.chat.messaging_service.execute_cpp_code_async", new_callable=AsyncMock, return_value=("ok", cpp_res)),
    ):
        resp = await svc.send_message(
            mock_async_session, uuid4(), chat_session.id, SendMessageRequest(message="Run code")
        )

    assert "Done computing." in resp.assistant_message.content
    assert "![Chart 1](data:image/png;base64,ABC)" in resp.assistant_message.content
    assert "Download a.out" in resp.assistant_message.content


@pytest.mark.anyio
async def test_stream_message_happy_path_and_web_search(mock_async_session):
    _attach_msg_refresh(mock_async_session)
    svc, _, mock_tool_llm = _make_messaging_service()
    chat_session = SimpleNamespace(
        id=uuid4(),
        scope_mode="none",
        video_id=None,
        research_run_id=None,
        is_archived=False,
        message_count=0,
    )

    async def _astream_raw(_messages):
        yield AIMessageChunk(content="Hello ")
        yield AIMessageChunk(content="world!")

    mock_tool_llm.astream_raw = _astream_raw

    with (
        patch("app.services.chat.messaging_service.get_session_or_404", new_callable=AsyncMock, return_value=chat_session),
        patch("app.services.chat.messaging_service.load_session_history", new_callable=AsyncMock, return_value=[]),
        patch("app.services.chat.messaging_service.build_scope_description", new_callable=AsyncMock, return_value=None),
        patch(
            "app.services.chat.messaging_service.search_web_sources",
            new_callable=AsyncMock,
            return_value=([{"index": 1, "url": "https://ex.com", "title": "Ex", "snippet": "S"}], "duckduckgo"),
        ),
        patch("app.services.chat.messaging_service.scrape_top_sources", new_callable=AsyncMock, return_value=[]),
        patch("app.services.chat.messaging_service.format_web_search_prompt", return_value="Formatted web"),
    ):
        events = [
            ev
            async for ev in svc.stream_message(
                mock_async_session,
                uuid4(),
                chat_session.id,
                SendMessageRequest(message="Latest news", web_search=True),
            )
        ]

    joined = "".join(events)
    assert "event: user" in joined
    assert '"status": "searching"' in joined
    assert '"status": "scraping"' in joined
    assert "event: delta" in joined
    assert "event: done" in joined
    assert chat_session.message_count == 2


@pytest.mark.anyio
async def test_stream_message_tool_execution_and_disconnect_cleanup(mock_async_session):
    _attach_msg_refresh(mock_async_session)
    svc, mock_llm, mock_tool_llm = _make_messaging_service()
    chat_session = SimpleNamespace(
        id=uuid4(),
        scope_mode="none",
        video_id=None,
        research_run_id=None,
        is_archived=False,
        message_count=0,
    )

    class _ChunkWithTool:
        content = ""
        tool_call_chunks = [{"name": "execute_python_code"}]
        tool_calls = [{"name": "execute_python_code", "args": {"code": "print(42)"}, "id": "t1"}]

    async def _astream_raw(_messages):
        yield _ChunkWithTool()

    async def _normal_astream(_messages):
        yield "Result is 42."

    mock_tool_llm.astream_raw = _astream_raw
    mock_normal_llm = MagicMock()
    mock_normal_llm.astream = _normal_astream
    mock_llm.get_llm.return_value = mock_normal_llm

    py_res = SimpleNamespace(images=[], artifacts=[], duration_ms=12.0, error=None)

    with (
        patch("app.services.chat.messaging_service.get_session_or_404", new_callable=AsyncMock, return_value=chat_session),
        patch("app.services.chat.messaging_service.load_session_history", new_callable=AsyncMock, return_value=[]),
        patch("app.services.chat.messaging_service.build_scope_description", new_callable=AsyncMock, return_value=None),
        patch("app.services.chat.messaging_service.execute_python_code_async", new_callable=AsyncMock, return_value=("42", py_res)),
    ):
        events = [
            ev
            async for ev in svc.stream_message(
                mock_async_session, uuid4(), chat_session.id, SendMessageRequest(message="calc")
            )
        ]

    joined = "".join(events)
    assert '"status": "executing_code"' in joined
    assert '"status": "code_executed"' in joined
    assert '"status": "generating"' in joined
    assert '"sandbox_executed": true' in joined

    # Client disconnect right after user message deletes user_msg and stops
    mock_async_session.delete = AsyncMock()
    mock_request = MagicMock()
    mock_request.is_disconnected = AsyncMock(return_value=True)

    with patch("app.services.chat.messaging_service.get_session_or_404", new_callable=AsyncMock, return_value=chat_session):
        disc_events = [
            ev
            async for ev in svc.stream_message(
                mock_async_session,
                uuid4(),
                chat_session.id,
                SendMessageRequest(message="cancel me"),
                request=mock_request,
            )
        ]

    assert len(disc_events) == 1
    assert "event: user" in disc_events[0]
    mock_async_session.delete.assert_awaited_once()


@pytest.mark.anyio
async def test_stream_message_yields_error_event_on_exception(mock_async_session):
    svc, _, _ = _make_messaging_service()

    with patch(
        "app.services.chat.messaging_service.get_session_or_404",
        new_callable=AsyncMock,
        side_effect=HTTPException(status_code=404, detail="Not found"),
    ):
        events = [
            ev
            async for ev in svc.stream_message(
                mock_async_session, uuid4(), uuid4(), SendMessageRequest(message="hi")
            )
        ]

    assert len(events) == 1
    assert events[0].startswith("event: error\n")
