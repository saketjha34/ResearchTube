"""
Unit tests for JinjaPromptTemplate (app/prompts/base.py).
"""

from unittest.mock import MagicMock

import pytest
from jinja2 import Environment, TemplateNotFound

from app.prompts.base import JinjaPromptTemplate


def test_from_string_renders_variables():
    template = JinjaPromptTemplate.from_string(
        "Hello {{ name }}! Count: {{ count }}",
        required_vars=["name", "count"],
    )
    assert template.render(name="ResearchTube", count=3) == "Hello ResearchTube! Count: 3"


def test_missing_required_variable_raises_value_error():
    template = JinjaPromptTemplate.from_string("Hello {{ user }}!", required_vars=["user"])
    with pytest.raises(ValueError, match="Missing required template variables"):
        template.render()


def test_init_without_name_or_string_raises_value_error():
    with pytest.raises(ValueError, match="Either template_name or template_string"):
        JinjaPromptTemplate()


def test_mock_jinja_environment_rendering():
    mock_tpl = MagicMock()
    mock_tpl.render.return_value = "MOCKED OUTPUT"
    mock_env = MagicMock(spec=Environment)
    mock_env.get_template.return_value = mock_tpl

    prompt = JinjaPromptTemplate("custom/sample.txt", required_vars=["topic"], env=mock_env)
    assert prompt.render(topic="RAG") == "MOCKED OUTPUT"
    mock_env.get_template.assert_called_once_with("custom/sample.txt")
    mock_tpl.render.assert_called_once_with(topic="RAG")


def test_missing_template_file_raises_file_not_found():
    mock_env = MagicMock(spec=Environment)
    mock_env.get_template.side_effect = TemplateNotFound("missing.txt")

    with pytest.raises(FileNotFoundError):
        JinjaPromptTemplate("missing.txt", env=mock_env)
