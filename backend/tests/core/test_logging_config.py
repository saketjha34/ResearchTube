"""Unit tests for app.core.logging_config."""

import logging

import structlog

from app.core.logging_config import configure_logging


def test_configure_logging_dev_and_prod():
    configure_logging(environment="dev")
    root = logging.getLogger()
    assert root.level == logging.INFO
    assert len(root.handlers) == 1
    formatter = root.handlers[0].formatter
    assert isinstance(formatter, structlog.stdlib.ProcessorFormatter)
    assert isinstance(formatter.processors[-1], structlog.dev.ConsoleRenderer)

    configure_logging(environment="prod")
    formatter_prod = logging.getLogger().handlers[0].formatter
    assert isinstance(formatter_prod.processors[-1], structlog.processors.JSONRenderer)

    for noisy in ("httpx", "httpcore", "sqlalchemy.engine", "LangChain"):
        assert logging.getLogger(noisy).level == logging.WARNING
