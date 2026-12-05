"""
Embedding Services for RAG.

Provides base embedding protocol, OpenAI embedding implementation (768 dimensions),
Gemini embedding implementation (768 dimensions), and a unified DualEmbeddingService
that defaults to OpenAI with automatic Gemini fallback and per-step logging.

Vector dimension: 768 (matching PostgreSQL pgvector column Vector(768)).
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Protocol, runtime_checkable

# pyrefly: ignore [missing-import]
import structlog
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_openai import OpenAIEmbeddings

from app.core.config import settings
from app.core.observability import trace_span

logger = structlog.get_logger("embeddings")

_TRACE_INPUT_PREVIEW_CHARS = 1_000
_TRACE_INPUT_PREVIEW_ITEMS = 5
_TRACE_VECTOR_PREVIEW_DIMENSIONS = 12


def _embedding_input_preview(payload: Any) -> dict[str, Any]:
    texts = payload if isinstance(payload, list) else [payload]
    return {
        "item_count": len(texts),
        "texts_preview": [
            str(text)[:_TRACE_INPUT_PREVIEW_CHARS]
            for text in texts[:_TRACE_INPUT_PREVIEW_ITEMS]
        ],
        "preview_item_count": min(len(texts), _TRACE_INPUT_PREVIEW_ITEMS),
    }


def _embedding_output_preview(result: Any, method: str) -> dict[str, Any]:
    vectors = result if method == "embed_documents" else [result]
    return {
        "item_count": len(vectors),
        "dimension": len(vectors[0]) if vectors else 0,
        "values_preview": [
            [round(float(value), 6) for value in vector[:_TRACE_VECTOR_PREVIEW_DIMENSIONS]]
            for vector in vectors[:_TRACE_INPUT_PREVIEW_ITEMS]
        ],
        "preview_item_count": min(len(vectors), _TRACE_INPUT_PREVIEW_ITEMS),
        "preview_dimension_count": min(
            len(vectors[0]) if vectors else 0, _TRACE_VECTOR_PREVIEW_DIMENSIONS
        ),
    }


def _traced_embedding_call(
    service: Any,
    method: str,
    payload: Any,
    *,
    provider: str,
    model: str,
    dimension: int,
    is_fallback: bool,
) -> Any:
    with trace_span(
        "embedding.provider_attempt",
        run_type="embedding",
        inputs=_embedding_input_preview(payload),
        metadata={
            "provider": provider,
            "model": model,
            "dimension": dimension,
            "operation": method,
            "is_fallback": is_fallback,
        },
        tags=[f"provider:{provider}", f"operation:{method}"],
    ) as trace:
        try:
            result = getattr(service, method)(payload)
        except Exception as exc:
            trace.add_metadata(outcome="error", error_type=type(exc).__name__)
            raise
        trace.add_metadata(outcome="success")
        trace.end(outputs=_embedding_output_preview(result, method))
        return result


@runtime_checkable
class BaseEmbeddingService(Protocol):
    """
    Protocol defining the embedding interface required by RAG retrievers and ingestors.
    """

    def embed_text(self, text: str) -> list[float]:
        ...

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        ...

    async def embed_text_async(self, text: str) -> list[float]:
        ...

    async def embed_documents_async(self, texts: list[str]) -> list[list[float]]:
        ...


# ==============================================================================
# GEMINI EMBEDDING SERVICE (Fallback)
# ==============================================================================

class GeminiEmbeddingService:
    """
    Gemini Embedding Service using GoogleGenerativeAIEmbeddings.
    Vector dimension: 768.
    """

    def __init__(
        self,
        model: str | None = None,
        dimension: int = 768,
    ) -> None:
        self.model = model or settings.EMBEDDING_MODEL
        self.dimension = dimension

        self.embeddings = GoogleGenerativeAIEmbeddings(
            model=self.model,
            google_api_key=settings.GEMINI_API_KEY,
            output_dimensionality=self.dimension,
        )

    def embed_text(self, text: str) -> list[float]:
        if not text:
            raise ValueError("Cannot embed empty text.")

        vector = self.embeddings.embed_query(text)
        if len(vector) != self.dimension:
            raise ValueError(
                f"Expected {self.dimension} dimensions, got {len(vector)}."
            )
        return vector

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        # Process in batches of 50 to respect Google API limits
        batch_size = 50
        all_vectors = []
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            vectors = self.embeddings.embed_documents(batch)
            for vector in vectors:
                if len(vector) != self.dimension:
                    raise ValueError(
                        f"Embedding dimension mismatch. Expected {self.dimension}, got {len(vector)}."
                    )
            all_vectors.extend(vectors)
        return all_vectors

    async def embed_text_async(self, text: str) -> list[float]:
        return await asyncio.to_thread(self.embed_text, text)

    async def embed_documents_async(self, texts: list[str]) -> list[list[float]]:
        return await asyncio.to_thread(self.embed_documents, texts)


# ==============================================================================
# OPENAI EMBEDDING SERVICE (Primary)
# ==============================================================================

class OpenAIEmbeddingService:
    """
    OpenAI Embedding Service using OpenAIEmbeddings (text-embedding-3-small).
    Configured with native 768-dimension reduction to match PostgreSQL Vector(768).
    """

    def __init__(
        self,
        model: str | None = None,
        dimension: int = 768,
    ) -> None:
        self.model = model or settings.OPENAI_EMBEDDING_MODEL
        self.dimension = dimension

        if not settings.OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY is not set in the environment.")

        self.embeddings = OpenAIEmbeddings(
            model=self.model,
            dimensions=self.dimension,
            api_key=settings.OPENAI_API_KEY,
        )

    def embed_text(self, text: str) -> list[float]:
        if not text:
            raise ValueError("Cannot embed empty text.")

        vector = self.embeddings.embed_query(text)
        if len(vector) != self.dimension:
            raise ValueError(
                f"Expected {self.dimension} dimensions, got {len(vector)}."
            )
        return vector

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        # Process in batches of 100 to prevent timeout and excessive request payload size
        batch_size = 100
        all_vectors = []
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            vectors = self.embeddings.embed_documents(batch)
            for vector in vectors:
                if len(vector) != self.dimension:
                    raise ValueError(
                        f"Embedding dimension mismatch. Expected {self.dimension}, got {len(vector)}."
                    )
            all_vectors.extend(vectors)
        return all_vectors

    async def embed_text_async(self, text: str) -> list[float]:
        return await asyncio.to_thread(self.embed_text, text)

    async def embed_documents_async(self, texts: list[str]) -> list[list[float]]:
        return await asyncio.to_thread(self.embed_documents, texts)


# ==============================================================================
# DUAL EMBEDDING SERVICE (Primary OpenAI with Gemini Fallback)
# ==============================================================================

class DualEmbeddingService:
    """
    Dual Embedding Service routing to the configured primary provider (Gemini or OpenAI),
    with fallback capabilities and per-step logging.
    Outputs vectors of dimension 768 in both cases.
    """

    def __init__(
        self,
        openai_model: str | None = None,
        gemini_model: str | None = None,
        dimension: int = 768,
        primary_provider: str | None = None,
    ) -> None:
        self.openai_model = openai_model or settings.OPENAI_EMBEDDING_MODEL
        self.gemini_model = gemini_model or settings.EMBEDDING_MODEL
        self.dimension = dimension
        self.primary_provider = (
            primary_provider or getattr(settings, "EMBEDDING_PROVIDER", "openai")
        ).lower()

        self.openai_service: OpenAIEmbeddingService | None = None
        if settings.OPENAI_API_KEY:
            try:
                self.openai_service = OpenAIEmbeddingService(
                    model=self.openai_model,
                    dimension=self.dimension,
                )
            except Exception as exc:
                logger.warning("dual_embedding.openai_init_failed", error=str(exc))
                print(f"[WARNING] Could not initialize OpenAIEmbeddingService: {exc}")

        self.gemini_service = GeminiEmbeddingService(
            model=self.gemini_model,
            dimension=self.dimension,
        )

    def embed_text(self, text: str) -> list[float]:
        # Determine service order based on primary_provider
        if self.primary_provider == "gemini":
            primary_svc, primary_name, primary_model = self.gemini_service, "gemini", self.gemini_model
            fallback_svc, fallback_name, fallback_model = self.openai_service, "openai", self.openai_model
        else:
            primary_svc, primary_name, primary_model = self.openai_service, "openai", self.openai_model
            fallback_svc, fallback_name, fallback_model = self.gemini_service, "gemini", self.gemini_model

        # 1. Attempt primary
        if primary_svc:
            start_time = time.perf_counter()
            logger.info("embedding.text.attempt", provider=primary_name, model=primary_model)
            print(f"[Embedding] Generating query embedding using {primary_name.title()} ({primary_model}, dim={self.dimension})...")
            try:
                vector = _traced_embedding_call(
                    primary_svc, "embed_text", text,
                    provider=primary_name, model=primary_model,
                    dimension=self.dimension, is_fallback=False,
                )
                elapsed = time.perf_counter() - start_time
                logger.info("embedding.text.success", provider=primary_name, latency=round(elapsed, 3))
                print(f"[Embedding] Completed query embedding using {primary_name.title()} in {elapsed:.2f}s")
                return vector
            except Exception as exc:
                elapsed = time.perf_counter() - start_time
                logger.warning(
                    "embedding.text.fallback",
                    failed_provider=primary_name,
                    error=str(exc),
                    fallback_provider=fallback_name,
                )
                print(f"[WARNING] {primary_name.title()} embedding failed: {exc}. Falling back to {fallback_name.title()} ({fallback_model})...")

        # 2. Fallback
        if fallback_svc:
            start_time = time.perf_counter()
            logger.info("embedding.text.attempt", provider=fallback_name, model=fallback_model, is_fallback=True)
            print(f"[Embedding] [Fallback] Generating query embedding using {fallback_name.title()} ({fallback_model}, dim={self.dimension})...")
            try:
                vector = _traced_embedding_call(
                    fallback_svc, "embed_text", text,
                    provider=fallback_name, model=fallback_model,
                    dimension=self.dimension, is_fallback=primary_svc is not None,
                )
                elapsed = time.perf_counter() - start_time
                logger.info("embedding.text.success", provider=fallback_name, latency=round(elapsed, 3), is_fallback=True)
                print(f"[Embedding] Completed query embedding using {fallback_name.title()} fallback in {elapsed:.2f}s")
                return vector
            except Exception as exc:
                logger.error("embedding.text.failed", error=str(exc))
                print(f"[ERROR] Both primary and fallback query embeddings failed: {exc}")
                raise

        raise RuntimeError("No embedding service available.")

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        # Determine service order based on primary_provider
        if self.primary_provider == "gemini":
            primary_svc, primary_name, primary_model = self.gemini_service, "gemini", self.gemini_model
            fallback_svc, fallback_name, fallback_model = self.openai_service, "openai", self.openai_model
        else:
            primary_svc, primary_name, primary_model = self.openai_service, "openai", self.openai_model
            fallback_svc, fallback_name, fallback_model = self.gemini_service, "gemini", self.gemini_model

        # 1. Attempt primary
        if primary_svc:
            start_time = time.perf_counter()
            logger.info("embedding.documents.attempt", provider=primary_name, model=primary_model, count=len(texts))
            print(f"[Embedding] Generating {len(texts)} document embeddings using {primary_name.title()} ({primary_model}, dim={self.dimension})...")
            try:
                vectors = _traced_embedding_call(
                    primary_svc, "embed_documents", texts,
                    provider=primary_name, model=primary_model,
                    dimension=self.dimension, is_fallback=False,
                )
                elapsed = time.perf_counter() - start_time
                logger.info("embedding.documents.success", provider=primary_name, count=len(texts), latency=round(elapsed, 3))
                print(f"[Embedding] Completed {len(texts)} document embeddings using {primary_name.title()} in {elapsed:.2f}s")
                return vectors
            except Exception as exc:
                elapsed = time.perf_counter() - start_time
                logger.warning(
                    "embedding.documents.fallback",
                    failed_provider=primary_name,
                    error=str(exc),
                    fallback_provider=fallback_name,
                )
                print(f"[WARNING] {primary_name.title()} document embeddings failed: {exc}. Falling back to {fallback_name.title()} ({fallback_model})...")

        # 2. Fallback
        if fallback_svc:
            start_time = time.perf_counter()
            logger.info("embedding.documents.attempt", provider=fallback_name, model=fallback_model, count=len(texts), is_fallback=True)
            print(f"[Embedding] [Fallback] Generating {len(texts)} document embeddings using {fallback_name.title()} ({fallback_model}, dim={self.dimension})...")
            try:
                vectors = _traced_embedding_call(
                    fallback_svc, "embed_documents", texts,
                    provider=fallback_name, model=fallback_model,
                    dimension=self.dimension, is_fallback=primary_svc is not None,
                )
                elapsed = time.perf_counter() - start_time
                logger.info("embedding.documents.success", provider=fallback_name, count=len(texts), latency=round(elapsed, 3), is_fallback=True)
                print(f"[Embedding] Completed {len(texts)} document embeddings using {fallback_name.title()} fallback in {elapsed:.2f}s")
                return vectors
            except Exception as exc:
                logger.error("embedding.documents.failed", error=str(exc))
                print(f"[ERROR] Both primary and fallback document embeddings failed: {exc}")
                raise

        raise RuntimeError("No embedding service available.")

    async def embed_text_async(self, text: str) -> list[float]:
        return await asyncio.to_thread(self.embed_text, text)

    async def embed_documents_async(self, texts: list[str]) -> list[list[float]]:
        return await asyncio.to_thread(self.embed_documents, texts)
