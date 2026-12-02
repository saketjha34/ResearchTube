"""
Unit tests for OpenAILLM and GeminiLLM (app/llm/openai.py, app/llm/gemini.py).
"""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from pydantic import BaseModel

from app.llm.gemini import GeminiLLM
from app.llm.openai import OpenAILLM


class _DummySchema(BaseModel):
    answer: str


def test_openai_llm_raises_when_api_key_missing():
    fake_settings = SimpleNamespace(OPENAI_MODEL="gpt-5.4-mini", OPENAI_API_KEY=None)
    with patch("app.llm.openai.settings", fake_settings):
        with pytest.raises(ValueError, match="OPENAI_API_KEY is not set"):
            OpenAILLM()


def test_openai_llm_init_and_structured_output():
    fake_settings = SimpleNamespace(OPENAI_MODEL="gpt-5.4-mini", OPENAI_API_KEY="sk-test")
    mock_chat = MagicMock()

    with (
        patch("app.llm.openai.settings", fake_settings),
        patch("app.llm.openai.ChatOpenAI", return_value=mock_chat) as mock_cls,
    ):
        provider = OpenAILLM(temperature=0.2)

    mock_cls.assert_called_once_with(
        model="gpt-5.4-mini",
        temperature=0.2,
        api_key="sk-test",
    )
    assert provider.get_llm() is mock_chat
    provider.with_structured_output(_DummySchema)
    mock_chat.with_structured_output.assert_called_once_with(_DummySchema)


def test_gemini_llm_init_and_structured_output():
    fake_settings = SimpleNamespace(GEMINI_API_KEY="AIza-test")
    mock_chat = MagicMock()

    with (
        patch("app.llm.gemini.settings", fake_settings),
        patch("app.llm.gemini.ChatGoogleGenerativeAI", return_value=mock_chat) as mock_cls,
    ):
        provider = GeminiLLM(model="gemini-3.5-flash", temperature=0.1)

    mock_cls.assert_called_once_with(
        model="gemini-3.5-flash",
        temperature=0.1,
        google_api_key="AIza-test",
    )
    assert provider.get_llm() is mock_chat
    provider.with_structured_output(_DummySchema)
    mock_chat.with_structured_output.assert_called_once_with(_DummySchema)
