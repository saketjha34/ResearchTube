"""Shared LangSmith tracing, metadata, and redaction utilities."""

from __future__ import annotations

from contextlib import contextmanager
from functools import lru_cache
import re
import sys
from typing import Any, Iterator, Mapping

import structlog
from langchain_core.runnables import RunnableConfig

from app.core.config import settings


_logger = structlog.get_logger("observability")
_SECRET_KEY_PARTS = (
    "authorization", "api_key", "apikey", "password", "secret",
    "database_url", "proxy_url", "access_token", "refresh_token", "token_hash",
)
_VECTOR_KEYS = ("embedding", "embeddings", "vector", "vectors")
_DATA_URL_RE = re.compile(r"data:[^;\s]+;base64,[A-Za-z0-9+/=]+", re.IGNORECASE)
_EMAIL_RE = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}(?![\w.-])")
_BEARER_RE = re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]+")
_KEY_RE = re.compile(
    r"(?i)\b(?:sk-[A-Za-z0-9_-]{12,}|AIza[A-Za-z0-9_-]{12,}|e2b_[A-Za-z0-9_-]{12,}|fc-[A-Za-z0-9_-]{12,})\b"
)
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b")
_MAX_STRING = 12_000


def tracing_enabled() -> bool:
    """Return whether trace export is explicitly opted in for this process."""
    api_key = settings.LANGSMITH_API_KEY
    return bool(
        settings.LANGSMITH_TRACING
        and isinstance(api_key, str)
        and api_key.strip()
    )


def _safe_error(exc: BaseException) -> str:
    """Keep observability warnings useful without leaking credentials."""
    return _redact_string(str(exc))


def _load_langsmith_module() -> Any:
    """Import LangSmith only after tracing has been explicitly enabled."""
    import langsmith

    return langsmith


def _load_langchain_tracer() -> Any:
    """Import the LangChain callback tracer lazily for optional operation."""
    from langchain_core.tracers.langchain import LangChainTracer

    return LangChainTracer


def _redact_string(value: str) -> str:
    value = _DATA_URL_RE.sub("[REDACTED_DATA_URL]", value)
    value = _BEARER_RE.sub("Bearer [REDACTED]", value)
    value = _JWT_RE.sub("[REDACTED_JWT]", value)
    value = _KEY_RE.sub("[REDACTED_API_KEY]", value)
    value = _EMAIL_RE.sub("[REDACTED_EMAIL]", value)
    if len(value) > _MAX_STRING:
        return value[:_MAX_STRING] + f"...[TRUNCATED {len(value) - _MAX_STRING} chars]"
    return value


def redact_trace_payload(value: Any, *, _key: str = "") -> Any:
    """Return a JSON-friendly copy with credentials and oversized payloads removed."""
    key = _key.lower()
    if key == "token" or any(part in key for part in _SECRET_KEY_PARTS):
        return "[REDACTED_SECRET]"
    if any(part == key or key.endswith(f"_{part}") for part in _VECTOR_KEYS):
        try:
            return {"redacted": True, "item_count": len(value)}
        except TypeError:
            return "[REDACTED_VECTOR]"
    if isinstance(value, Mapping):
        return {str(k): redact_trace_payload(v, _key=str(k)) for k, v in value.items()}
    if hasattr(value, "model_dump") and callable(value.model_dump):
        try:
            return redact_trace_payload(value.model_dump(), _key=_key)
        except Exception:
            pass
    if isinstance(value, (list, tuple, set)):
        return [redact_trace_payload(v, _key=_key) for v in value]
    if isinstance(value, str):
        return _redact_string(value)
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return _redact_string(str(value))


@lru_cache(maxsize=1)
def get_langsmith_client() -> Any | None:
    """Create the exporter lazily and fail open when it is unavailable."""
    if not tracing_enabled():
        return None
    try:
        langsmith = _load_langsmith_module()
        return langsmith.Client(
            api_url=settings.LANGSMITH_ENDPOINT,
            api_key=settings.LANGSMITH_API_KEY,
            anonymizer=lambda payload: redact_trace_payload(payload),
            hide_inputs=lambda inputs: redact_trace_payload(inputs),
            hide_outputs=lambda outputs: redact_trace_payload(outputs),
        )
    except Exception as exc:
        _logger.warning(
            "langsmith.client_unavailable",
            error=_safe_error(exc),
            tracing_disabled_for_process=True,
        )
        return None


def flush_langsmith() -> None:
    client = get_langsmith_client() if tracing_enabled() else None
    if client is None:
        return
    try:
        client.flush()
    except Exception as exc:  # observability must never break shutdown
        _logger.warning("langsmith.flush_failed", error=_safe_error(exc))


def build_trace_metadata(
    *,
    user_id: Any,
    username: str | None,
    pipeline: str,
    **extra: Any,
) -> dict[str, Any]:
    metadata: dict[str, Any] = {
        "user_id": str(user_id),
        "pipeline": pipeline,
        "environment": settings.LANGSMITH_AGENT_ENVIRONMENT,
    }
    if username:
        metadata["username"] = username
    metadata.update({key: str(val) if hasattr(val, "hex") else val for key, val in extra.items() if val is not None})
    return redact_trace_payload(metadata)


def build_runnable_config(
    *,
    run_name: str,
    metadata: Mapping[str, Any],
    tags: list[str] | None = None,
) -> RunnableConfig:
    config = RunnableConfig(
        run_name=run_name,
        metadata=dict(metadata),
        tags=tags or [],
    )
    client = get_langsmith_client()
    if client is not None:
        try:
            tracer_class = _load_langchain_tracer()
            tracer = tracer_class(
                project_name=settings.LANGSMITH_PROJECT,
                client=client,
                tags=tags or [],
            )
            if hasattr(tracer, "raise_error"):
                tracer.raise_error = False
            config["callbacks"] = [tracer]
        except Exception as exc:
            _logger.warning(
                "langsmith.callback_unavailable",
                error=_safe_error(exc),
            )
    return config


class TraceHandle:
    """Small adapter shared by real and disabled trace scopes."""

    def __init__(self, run_tree: Any = None) -> None:
        self._run_tree = run_tree

    def add_metadata(self, **values: Any) -> None:
        if self._run_tree is not None:
            try:
                self._run_tree.metadata.update(redact_trace_payload(values))
            except Exception as exc:
                _logger.warning(
                    "langsmith.metadata_update_failed",
                    error=_safe_error(exc),
                )

    def end(self, outputs: Mapping[str, Any] | None = None) -> None:
        if self._run_tree is not None:
            try:
                self._run_tree.end(outputs=redact_trace_payload(outputs or {}))
            except Exception as exc:
                _logger.warning(
                    "langsmith.span_end_failed",
                    error=_safe_error(exc),
                )


@contextmanager
def trace_span(
    name: str,
    *,
    run_type: str = "chain",
    inputs: Mapping[str, Any] | None = None,
    metadata: Mapping[str, Any] | None = None,
    tags: list[str] | None = None,
) -> Iterator[TraceHandle]:
    """Create a redacted span or a fail-open no-op when tracing cannot run."""
    client = get_langsmith_client()
    if client is None:
        yield TraceHandle()
        return
    try:
        langsmith = _load_langsmith_module()
        trace_context = langsmith.trace(
            name=name,
            run_type=run_type,
            inputs=redact_trace_payload(inputs or {}),
            metadata=redact_trace_payload(metadata or {}),
            tags=tags or [],
            project_name=settings.LANGSMITH_PROJECT,
            client=client,
        )
        run_tree = trace_context.__enter__()
    except Exception as exc:
        _logger.warning(
            "langsmith.span_start_failed",
            span_name=name,
            error=_safe_error(exc),
        )
        yield TraceHandle()
        return

    try:
        yield TraceHandle(run_tree)
    except BaseException:
        exc_info = sys.exc_info()
        try:
            trace_context.__exit__(*exc_info)
        except Exception as trace_exc:
            _logger.warning(
                "langsmith.span_finalize_failed",
                span_name=name,
                error=_safe_error(trace_exc),
            )
        raise
    else:
        try:
            trace_context.__exit__(None, None, None)
        except Exception as exc:
            _logger.warning(
                "langsmith.span_finalize_failed",
                span_name=name,
                error=_safe_error(exc),
            )
