"""
Unit tests for EmailService (app/external_services/email_service.py).
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.external_services.email_service import EmailService


def test_send_smtp_sync_raises_when_config_missing():
    service = EmailService()
    fake_settings = SimpleNamespace(SMTP_HOST="", SMTP_USER="", SMTP_PASSWORD="")
    with patch("app.external_services.email_service.settings", fake_settings):
        with pytest.raises(ValueError, match="SMTP_HOST, SMTP_USER, and SMTP_PASSWORD"):
            service._send_smtp_sync("user@example.com", "Subj", "<p>Hi</p>")


def test_send_smtp_sync_uses_tls_on_port_587():
    service = EmailService()
    fake_settings = SimpleNamespace(
        SMTP_HOST="smtp.gmail.com",
        SMTP_PORT=587,
        SMTP_USER="sender@gmail.com",
        SMTP_PASSWORD="abcd efgh ijkl mnop",
        SMTP_USE_TLS=True,
        EMAIL_FROM="ResearchTubeAI <sender@gmail.com>",
    )
    mock_server = MagicMock()

    with (
        patch("app.external_services.email_service.settings", fake_settings),
        patch("app.external_services.email_service.smtplib.SMTP", return_value=mock_server) as mock_smtp,
    ):
        ok = service._send_smtp_sync("to@example.com", "Subject", "<p>Hello</p>", "Hello")

    assert ok is True
    mock_smtp.assert_called_once_with("smtp.gmail.com", 587, timeout=20)
    mock_server.starttls.assert_called_once()
    mock_server.login.assert_called_once_with("sender@gmail.com", "abcdefghijklmnop")
    mock_server.sendmail.assert_called_once()
    mock_server.quit.assert_called_once()


def test_send_smtp_sync_uses_ssl_on_port_465():
    service = EmailService()
    fake_settings = SimpleNamespace(
        SMTP_HOST="smtp.gmail.com",
        SMTP_PORT=465,
        SMTP_USER="sender@gmail.com",
        SMTP_PASSWORD="secret",
        SMTP_USE_TLS=False,
        EMAIL_FROM=None,
    )
    mock_server = MagicMock()

    with (
        patch("app.external_services.email_service.settings", fake_settings),
        patch("app.external_services.email_service.smtplib.SMTP_SSL", return_value=mock_server) as mock_ssl,
    ):
        ok = service._send_smtp_sync("to@example.com", "Subject", "<p>Hello</p>")

    assert ok is True
    mock_ssl.assert_called_once_with("smtp.gmail.com", 465, timeout=20)
    mock_server.login.assert_called_once_with("sender@gmail.com", "secret")


@pytest.mark.anyio
async def test_send_email_mock_provider_skips_smtp():
    service = EmailService()
    fake_settings = SimpleNamespace(EMAIL_PROVIDER="mock")

    with (
        patch("app.external_services.email_service.settings", fake_settings),
        patch.object(service, "_send_smtp_sync") as mock_sync,
    ):
        ok = await service.send_email("to@example.com", "Test", "<p>Body</p>", "Body")

    assert ok is True
    mock_sync.assert_not_called()


@pytest.mark.anyio
async def test_send_email_returns_false_on_smtp_error():
    service = EmailService()
    fake_settings = SimpleNamespace(EMAIL_PROVIDER="smtp")

    with (
        patch("app.external_services.email_service.settings", fake_settings),
        patch.object(service, "_send_smtp_sync", side_effect=RuntimeError("SMTP down")),
    ):
        ok = await service.send_email("to@example.com", "Test", "<p>Body</p>")

    assert ok is False


@pytest.mark.anyio
async def test_send_password_reset_email_renders_and_dispatches():
    service = EmailService()

    with (
        patch.object(service, "render_template", side_effect=["<html>reset</html>", "text reset"]) as mock_render,
        patch.object(service, "send_email", new_callable=AsyncMock, return_value=True) as mock_send,
    ):
        ok = await service.send_password_reset_email(
            to_email="alice@example.com",
            username="alice",
            reset_url="https://app.test/reset?token=abc",
            expire_minutes=15,
        )

    assert ok is True
    assert mock_render.call_count == 2
    mock_send.assert_awaited_once_with(
        to_email="alice@example.com",
        subject="Reset your ResearchTube password",
        html_content="<html>reset</html>",
        text_content="text reset",
    )
