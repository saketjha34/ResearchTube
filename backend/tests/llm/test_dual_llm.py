"""
Unit tests for DualLLM, DualStructuredOutput, and DualLLMRunnable (app/llm/dual.py).
"""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from pydantic import BaseModel

from app.llm.dual import DualLLM, DualLLMRunnable, DualStructuredOutput


class _SampleOut(BaseModel):
    value: str


def _make_mock_provider():
    provider = MagicMock()
    chat = MagicMock()
    structured = MagicMock()
    provider.get_llm.return_value = chat
    provider.with_structured_output.return_value = structured
    return provider, chat, structured


def test_dual_structured_output_uses_openai_primary():
    openai_p, _, openai_struct = _make_mock_provider()
    gemini_p, _, gemini_struct = _make_mock_provider()
    expected = _SampleOut(value="from-openai")
    openai_struct.invoke.return_value = expected

    runner = DualStructuredOutput(_SampleOut, "gpt-5", "gemini-3.5", openai_p, gemini_p)
    res = runner.invoke("prompt")

    assert res == expected
    openai_struct.invoke.assert_called_once_with("prompt")
    gemini_struct.invoke.assert_not_called()


def test_dual_structured_output_falls_back_to_gemini_on_error():
    openai_p, _, openai_struct = _make_mock_provider()
    gemini_p, _, gemini_struct = _make_mock_provider()
    openai_struct.invoke.side_effect = RuntimeError("rate limited")
    gemini_struct.invoke.return_value = _SampleOut(value="from-gemini")

    runner = DualStructuredOutput(_SampleOut, "gpt-5", "gemini-3.5", openai_p, gemini_p)
    res = runner.invoke("prompt")

    assert res.value == "from-gemini"
    gemini_struct.invoke.assert_called_once_with("prompt")


def test_dual_structured_output_raises_when_both_fail():
    openai_p, _, openai_struct = _make_mock_provider()
    gemini_p, _, gemini_struct = _make_mock_provider()
    openai_struct.invoke.side_effect = RuntimeError("openai down")
    gemini_struct.invoke.side_effect = RuntimeError("gemini down")

    runner = DualStructuredOutput(_SampleOut, "gpt-5", "gemini-3.5", openai_p, gemini_p)
    with pytest.raises(RuntimeError, match="gemini down"):
        runner.invoke("prompt")


def test_dual_llm_runnable_invoke_and_fallback():
    openai_p, openai_chat, _ = _make_mock_provider()
    gemini_p, gemini_chat, _ = _make_mock_provider()
    openai_chat.invoke.side_effect = RuntimeError("timeout")
    gemini_chat.invoke.return_value = "gemini reply"

    runnable = DualLLMRunnable("gpt-5", "gemini-3.5", openai_p, gemini_p)
    assert runnable.invoke("hello") == "gemini reply"
    openai_chat.invoke.assert_called_once_with("hello")
    gemini_chat.invoke.assert_called_once_with("hello")


@pytest.mark.anyio
async def test_dual_llm_runnable_astream_falls_back_before_first_chunk():
    openai_p, openai_chat, _ = _make_mock_provider()
    gemini_p, gemini_chat, _ = _make_mock_provider()

    async def _failing_stream(*args, **kwargs):
        raise RuntimeError("connection refused")
        yield  # pragma: no cover

    async def _gemini_stream(*args, **kwargs):
        yield MagicMock(content="Hello ")
        yield MagicMock(content=[{"text": "World"}])

    openai_chat.astream = _failing_stream
    gemini_chat.astream = _gemini_stream

    runnable = DualLLMRunnable("gpt-5", "gemini-3.5", openai_p, gemini_p)
    chunks = [c async for c in runnable.astream("hi")]

    assert chunks == ["Hello ", "World"]


@pytest.mark.anyio
async def test_dual_llm_runnable_astream_raises_if_interrupted_mid_stream():
    openai_p, openai_chat, _ = _make_mock_provider()
    gemini_p, _, _ = _make_mock_provider()

    async def _interrupted_stream(*args, **kwargs):
        yield MagicMock(content="partial")
        raise RuntimeError("stream reset")

    openai_chat.astream = _interrupted_stream
    runnable = DualLLMRunnable("gpt-5", "gemini-3.5", openai_p, gemini_p)

    collected = []
    with pytest.raises(RuntimeError, match="stream reset"):
        async for chunk in runnable.astream("hi"):
            collected.append(chunk)

    assert collected == ["partial"]


def test_dual_llm_bind_tools_wires_both_providers():
    fake_settings = SimpleNamespace(
        OPENAI_MODEL="gpt-5",
        GEMINI_MODEL="gemini-3.5",
        OPENAI_API_KEY="sk-test",
    )
    openai_p, openai_chat, _ = _make_mock_provider()
    gemini_p, gemini_chat, _ = _make_mock_provider()
    dummy_tool = MagicMock()

    with (
        patch("app.llm.dual.settings", fake_settings),
        patch("app.llm.dual.OpenAILLM", return_value=openai_p),
        patch("app.llm.dual.GeminiLLM", return_value=gemini_p),
    ):
        dual = DualLLM()
        bound = dual.bind_tools([dummy_tool])

    openai_chat.bind_tools.assert_called_once_with([dummy_tool])
    gemini_chat.bind_tools.assert_called_once_with([dummy_tool])
    assert isinstance(bound, DualLLMRunnable)
