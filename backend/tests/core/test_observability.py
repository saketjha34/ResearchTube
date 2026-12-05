"""Unit tests for LangSmith metadata, redaction, and disabled operation."""

from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.core import observability


def test_build_trace_metadata_includes_stable_user_and_username(monkeypatch):
    user_id = uuid4()
    monkeypatch.setattr(observability.settings, "LANGSMITH_AGENT_ENVIRONMENT", "test")

    metadata = observability.build_trace_metadata(
        user_id=user_id,
        username="langsmith_test",
        pipeline="chat",
        session_id=uuid4(),
        streaming=True,
    )

    assert metadata["user_id"] == str(user_id)
    assert metadata["username"] == "langsmith_test"
    assert metadata["pipeline"] == "chat"
    assert metadata["environment"] == "test"
    assert metadata["streaming"] is True


def test_build_trace_metadata_omits_missing_username():
    metadata = observability.build_trace_metadata(
        user_id=uuid4(), username=None, pipeline="youtube_research"
    )
    assert "username" not in metadata


def test_redact_trace_payload_removes_sensitive_and_large_values():
    payload = observability.redact_trace_payload({
        "email": "person@example.com",
        "authorization": "Bearer abc.def.ghi",
        "api_key": "sk-super-secret-value",
        "embedding": [0.1, 0.2, 0.3],
        "token_count": 42,
        "image": "data:image/png;base64,QUJDRA==",
        "safe": "keep this",
    })

    assert payload["email"] == "[REDACTED_EMAIL]"
    assert payload["authorization"] == "[REDACTED_SECRET]"
    assert payload["api_key"] == "[REDACTED_SECRET]"
    assert payload["embedding"] == {"redacted": True, "item_count": 3}
    assert payload["token_count"] == 42
    assert payload["image"] == "[REDACTED_DATA_URL]"
    assert payload["safe"] == "keep this"


def test_disabled_tracing_does_not_create_client(monkeypatch):
    observability.get_langsmith_client.cache_clear()
    monkeypatch.setattr(observability.settings, "LANGSMITH_TRACING", False)
    monkeypatch.setattr(observability.settings, "LANGSMITH_API_KEY", None)

    assert observability.get_langsmith_client() is None
    with observability.trace_span("disabled") as trace:
        trace.add_metadata(outcome="success")
        trace.end(outputs={"ok": True})

    config = observability.build_runnable_config(
        run_name="test", metadata={"user_id": "u1"}
    )
    assert "callbacks" not in config
    observability.get_langsmith_client.cache_clear()


def test_blank_key_keeps_tracing_disabled(monkeypatch):
    monkeypatch.setattr(observability.settings, "LANGSMITH_TRACING", True)
    monkeypatch.setattr(observability.settings, "LANGSMITH_API_KEY", "   ")

    assert observability.tracing_enabled() is False


def test_client_initialization_failure_fails_open(monkeypatch):
    class BrokenLangSmith:
        @staticmethod
        def Client(**_kwargs):
            raise RuntimeError("client setup failed")

    observability.get_langsmith_client.cache_clear()
    monkeypatch.setattr(observability.settings, "LANGSMITH_TRACING", True)
    monkeypatch.setattr(observability.settings, "LANGSMITH_API_KEY", "test-key")
    monkeypatch.setattr(
        observability, "_load_langsmith_module", lambda: BrokenLangSmith
    )

    assert observability.get_langsmith_client() is None
    config = observability.build_runnable_config(
        run_name="still-runs", metadata={"pipeline": "test"}
    )
    assert "callbacks" not in config
    observability.get_langsmith_client.cache_clear()


def test_callback_initialization_failure_fails_open(monkeypatch):
    monkeypatch.setattr(observability, "get_langsmith_client", lambda: object())

    def broken_tracer_loader():
        raise ImportError("tracer unavailable")

    monkeypatch.setattr(observability, "_load_langchain_tracer", broken_tracer_loader)

    config = observability.build_runnable_config(
        run_name="still-runs", metadata={"pipeline": "test"}
    )
    assert "callbacks" not in config


def test_span_start_failure_becomes_noop(monkeypatch):
    monkeypatch.setattr(observability, "get_langsmith_client", lambda: object())

    def broken_trace(**_kwargs):
        raise RuntimeError("trace unavailable")

    monkeypatch.setattr(
        observability,
        "_load_langsmith_module",
        lambda: SimpleNamespace(trace=broken_trace),
    )

    completed = False
    with observability.trace_span("optional") as trace:
        trace.add_metadata(outcome="success")
        trace.end(outputs={"ok": True})
        completed = True

    assert completed is True


def test_span_finalize_failure_never_masks_application_result_or_error(monkeypatch):
    class FakeRunTree:
        metadata: dict = {}

        def end(self, **_kwargs):
            return None

    class BrokenExitContext:
        def __enter__(self):
            return FakeRunTree()

        def __exit__(self, *_args):
            raise RuntimeError("export failed")

    monkeypatch.setattr(observability, "get_langsmith_client", lambda: object())
    monkeypatch.setattr(
        observability,
        "_load_langsmith_module",
        lambda: SimpleNamespace(trace=lambda **_kwargs: BrokenExitContext()),
    )

    with observability.trace_span("successful-work"):
        result = "application result"
    assert result == "application result"

    with pytest.raises(ValueError, match="application failed"):
        with observability.trace_span("failed-work"):
            raise ValueError("application failed")
