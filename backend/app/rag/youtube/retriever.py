"""
YouTube Transcript Retriever (Hybrid: pgvector + BM25 Full-Text Search via Reciprocal Rank Fusion).

Agent 2 and Chatbot use this module to retrieve the transcript chunks most relevant to
the user's research question or query from PostgreSQL.

Hybrid Search combines:
1. Dense Vector Search (pgvector cosine distance) for broad semantic understanding.
2. Sparse Lexical Search (PostgreSQL tsvector + tsquery with ts_rank_cd) for exact command names,
   code snippets, tools, error codes, and technical keywords.
3. Reciprocal Rank Fusion (RRF):
      RRF_score(d) = sum_{m in {vector, bm25}} (1.0 / (k + rank_m(d)))
   with calibrated similarity score to preserve downstream compatibility with similarity thresholds.

Filtering is scoped by:
- research_run_id (prevents cross-run contamination)
- db_video_ids (youtube_videos.id DB UUIDs)
"""

from __future__ import annotations

import asyncio
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.youtube import TranscriptChunk
from app.rag.embeddings import (
    BaseEmbeddingService,
    DualEmbeddingService,
)
from app.core.observability import trace_span


_TRACE_TEXT_PREVIEW_CHARS = 1_000
_TRACE_VECTOR_PREVIEW_DIMENSIONS = 12


def _trace_result_preview(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return useful retrieval evidence without exporting unbounded transcripts."""
    preview: list[dict[str, Any]] = []
    for item in results:
        text = str(item.get("text") or "")
        preview.append({
            key: value
            for key, value in {
                "chunk_id": item.get("chunk_id"),
                "video_id": item.get("video_id"),
                "chunk_index": item.get("chunk_index"),
                "text": text[:_TRACE_TEXT_PREVIEW_CHARS],
                "text_truncated": len(text) > _TRACE_TEXT_PREVIEW_CHARS,
                "language": item.get("language"),
                "start_time": item.get("start_time"),
                "end_time": item.get("end_time"),
                "similarity": item.get("similarity"),
                "dense_rank": item.get("dense_rank"),
                "bm25_rank": item.get("bm25_rank"),
                "bm25_score": item.get("bm25_score"),
                "rrf_score": item.get("rrf_score"),
            }.items()
            if value is not None
        })
    return preview


class YouTubeTranscriptRetriever:
    """
    Retriever specialized for YouTube video transcript chunks stored in PostgreSQL
    using pgvector dense embeddings and full-text search (tsvector/BM25) fused via RRF.
    Defaults to DualEmbeddingService (OpenAI primary, Gemini fallback).
    """

    def __init__(
        self,
        embedding_service: BaseEmbeddingService | None = None,
    ) -> None:
        self.embedding_service = embedding_service or DualEmbeddingService()

    async def dense_search(
        self,
        session: AsyncSession,
        query: str,
        top_k: int = 10,
        db_video_ids: list[UUID] | None = None,
        research_run_id: UUID | None = None,
    ) -> list[dict[str, Any]]:
        """
        Retrieve top-K chunks via dense vector cosine distance.
        """
        if not query:
            raise ValueError("Query cannot be empty.")
        if top_k <= 0:
            raise ValueError("top_k must be greater than 0.")

        with trace_span(
            "rag.query_embedding",
            run_type="embedding",
            inputs={"query": query},
            metadata={"operation": "dense_query_embedding"},
        ) as trace:
            query_embedding = await self.embedding_service.embed_text_async(query)
            trace.end(outputs={
                "dimension": len(query_embedding),
                "values_preview": [
                    round(float(value), 6)
                    for value in query_embedding[:_TRACE_VECTOR_PREVIEW_DIMENSIONS]
                ],
                "preview_dimension_count": min(
                    len(query_embedding), _TRACE_VECTOR_PREVIEW_DIMENSIONS
                ),
            })
        distance = TranscriptChunk.embedding.cosine_distance(query_embedding)

        stmt = (
            select(
                TranscriptChunk,
                distance.label("distance"),
            )
            .where(TranscriptChunk.embedding.is_not(None))
        )

        if research_run_id is not None:
            stmt = stmt.where(TranscriptChunk.research_run_id == research_run_id)

        if db_video_ids:
            stmt = stmt.where(TranscriptChunk.video_id.in_(db_video_ids))

        stmt = stmt.order_by(distance).limit(top_k)
        with trace_span(
            "rag.dense_search",
            run_type="retriever",
            inputs={"query": query},
            metadata={
                "top_k": top_k,
                "research_run_id": research_run_id,
                "video_filter_count": len(db_video_ids or []),
            },
        ) as trace:
            result = await session.execute(stmt)
            rows = result.all()
            retrieved: list[dict[str, Any]] = []
            for rank, row in enumerate(rows, start=1):
                chunk: TranscriptChunk = row[0]
                distance_value = row[1]
                similarity = 1.0 - float(distance_value)

                retrieved.append({
                    "chunk_id": str(chunk.id),
                    "video_id": str(chunk.video_id),
                    "chunk_index": chunk.chunk_index,
                    "text": chunk.text,
                    "language": chunk.language,
                    "start_time": chunk.start_time,
                    "end_time": chunk.end_time,
                    "similarity": similarity,
                    "dense_rank": rank,
                })
            trace.end(outputs={
                "result_count": len(retrieved),
                "results": _trace_result_preview(retrieved),
            })

        return retrieved

    async def bm25_search(
        self,
        session: AsyncSession,
        query: str,
        top_k: int = 10,
        db_video_ids: list[UUID] | None = None,
        research_run_id: UUID | None = None,
    ) -> list[dict[str, Any]]:
        """
        Retrieve top-K chunks via PostgreSQL native Full-Text Search (tsvector + tsquery).
        Uses websearch_to_tsquery with fallback to plainto_tsquery for robust text parsing.
        """
        clean_query = query.strip()
        if not clean_query or top_k <= 0:
            return []

        tsvector_expr = func.to_tsvector("english", TranscriptChunk.text)

        rows: list[Any] = []
        retrieved: list[dict[str, Any]] = []
        for tsquery_fn_name in ["websearch_to_tsquery", "plainto_tsquery"]:
            try:
                tsquery_fn = getattr(func, tsquery_fn_name)
                tsquery_expr = tsquery_fn("english", clean_query)
                rank_expr = func.ts_rank_cd(tsvector_expr, tsquery_expr)

                stmt = (
                    select(
                        TranscriptChunk,
                        rank_expr.label("rank"),
                    )
                    .where(tsvector_expr.op("@@")(tsquery_expr))
                )

                if research_run_id is not None:
                    stmt = stmt.where(TranscriptChunk.research_run_id == research_run_id)

                if db_video_ids:
                    stmt = stmt.where(TranscriptChunk.video_id.in_(db_video_ids))

                stmt = stmt.order_by(rank_expr.desc()).limit(top_k)
                with trace_span(
                    "rag.bm25_search",
                    run_type="retriever",
                    inputs={"query": clean_query},
                    metadata={
                        "query_function": tsquery_fn_name,
                        "top_k": top_k,
                        "research_run_id": research_run_id,
                        "video_filter_count": len(db_video_ids or []),
                    },
                ) as trace:
                    result = await session.execute(stmt)
                    rows = result.all()
                    retrieved = []
                    for result_rank, row in enumerate(rows, start=1):
                        chunk: TranscriptChunk = row[0]
                        retrieved.append({
                            "chunk_id": str(chunk.id),
                            "video_id": str(chunk.video_id),
                            "chunk_index": chunk.chunk_index,
                            "text": chunk.text,
                            "language": chunk.language,
                            "start_time": chunk.start_time,
                            "end_time": chunk.end_time,
                            "bm25_rank": result_rank,
                            "bm25_score": float(row[1]),
                        })
                    trace.end(outputs={
                        "result_count": len(retrieved),
                        "results": _trace_result_preview(retrieved),
                    })
                if rows:
                    break
            except Exception:
                continue

        return retrieved

    async def hybrid_search(
        self,
        session: AsyncSession,
        query: str,
        top_k: int = 10,
        db_video_ids: list[UUID] | None = None,
        research_run_id: UUID | None = None,
        rrf_k: int = 60,
    ) -> list[dict[str, Any]]:
        """
        Hybrid search combining dense pgvector search and BM25 lexical search via
        Reciprocal Rank Fusion (RRF).

        Parameters
        ----------
        session:
            Active AsyncSession.
        query:
            User research question or prompt text.
        top_k:
            Number of top results to return.
        db_video_ids:
            Optional filter by video IDs.
        research_run_id:
            Optional filter by research run ID.
        rrf_k:
            RRF smoothing constant (default: 60).
        """
        candidate_k = max(top_k * 2, 10)

        # Concurrently execute dense and BM25 queries
        with trace_span(
            "rag.hybrid_search",
            run_type="retriever",
            inputs={"query": query},
            metadata={
                "top_k": top_k,
                "candidate_k": candidate_k,
                "rrf_k": rrf_k,
                "research_run_id": research_run_id,
                "video_filter_count": len(db_video_ids or []),
            },
        ) as trace:
            dense_results, bm25_results = await asyncio.gather(
                self.dense_search(
                    session=session,
                    query=query,
                    top_k=candidate_k,
                    db_video_ids=db_video_ids,
                    research_run_id=research_run_id,
                ),
                self.bm25_search(
                    session=session,
                    query=query,
                    top_k=candidate_k,
                    db_video_ids=db_video_ids,
                    research_run_id=research_run_id,
                ),
                return_exceptions=True,
            )
            if isinstance(dense_results, Exception):
                trace.add_metadata(dense_error_type=type(dense_results).__name__)
                dense_results = []
            if isinstance(bm25_results, Exception):
                trace.add_metadata(bm25_error_type=type(bm25_results).__name__)
                bm25_results = []

            if not bm25_results:
                final_results = dense_results[:top_k]
                fusion_mode = "dense_only"
            elif not dense_results:
                final_results = []
                fusion_mode = "bm25_only"
                for item in bm25_results[:top_k]:
                    rank = item["bm25_rank"]
                    calibrated_sim = 0.50 + 0.35 * (1.0 - (rank - 1) / float(candidate_k))
                    item_copy = dict(item)
                    item_copy["similarity"] = round(calibrated_sim, 4)
                    final_results.append(item_copy)
            else:
                fusion_mode = "rrf"
                dense_map = {item["chunk_id"]: item for item in dense_results}
                bm25_map = {item["chunk_id"]: item for item in bm25_results}
                all_chunk_ids = list(dict.fromkeys(list(dense_map) + list(bm25_map)))
                max_possible_rrf = 2.0 / (rrf_k + 1)
                fused_items: list[dict[str, Any]] = []
                for chunk_id in all_chunk_ids:
                    dense_item = dense_map.get(chunk_id)
                    bm25_item = bm25_map.get(chunk_id)
                    dense_rank = dense_item["dense_rank"] if dense_item else None
                    bm25_rank = bm25_item["bm25_rank"] if bm25_item else None
                    rrf_score = 0.0
                    if dense_rank is not None:
                        rrf_score += 1.0 / (rrf_k + dense_rank)
                    if bm25_rank is not None:
                        rrf_score += 1.0 / (rrf_k + bm25_rank)
                    norm_rrf = min(1.0, rrf_score / max_possible_rrf)
                    if dense_item is not None:
                        dense_sim = float(dense_item["similarity"])
                        calibrated_sim = max(
                            dense_sim, (dense_sim * 0.70) + (norm_rrf * 0.30)
                        )
                    else:
                        calibrated_sim = 0.50 + 0.35 * (
                            1.0 - (bm25_rank - 1) / float(candidate_k)
                        )
                    source_item = dense_item or bm25_item
                    fused_items.append({
                        "chunk_id": chunk_id,
                        "video_id": source_item["video_id"],
                        "chunk_index": source_item["chunk_index"],
                        "text": source_item["text"],
                        "language": source_item.get("language"),
                        "start_time": source_item.get("start_time"),
                        "end_time": source_item.get("end_time"),
                        "similarity": round(calibrated_sim, 4),
                        "rrf_score": round(rrf_score, 6),
                        "dense_rank": dense_rank,
                        "bm25_rank": bm25_rank,
                        "bm25_score": bm25_item.get("bm25_score") if bm25_item else None,
                    })
                fused_items.sort(key=lambda item: item["rrf_score"], reverse=True)
                final_results = fused_items[:top_k]

            trace.end(outputs={
                "fusion_mode": fusion_mode,
                "dense_count": len(dense_results),
                "bm25_count": len(bm25_results),
                "result_count": len(final_results),
                "results": _trace_result_preview(final_results),
            })
            return final_results

    async def similarity_search(
        self,
        session: AsyncSession,
        query: str,
        top_k: int = 10,
        db_video_ids: list[UUID] | None = None,
        research_run_id: UUID | None = None,
        enable_hybrid: bool = True,
    ) -> list[dict[str, Any]]:
        """
        Retrieve the top-K transcript chunks most relevant to `query`.
        By default, uses Hybrid Search (Dense + BM25 via Reciprocal Rank Fusion)
        with zero-regression fallback to dense vector search.
        """
        if not query:
            raise ValueError("Query cannot be empty.")
        if top_k <= 0:
            raise ValueError("top_k must be greater than 0.")

        if enable_hybrid:
            try:
                return await self.hybrid_search(
                    session=session,
                    query=query,
                    top_k=top_k,
                    db_video_ids=db_video_ids,
                    research_run_id=research_run_id,
                )
            except Exception:
                # Seamless fallback to pure dense search if hybrid encounters any issue
                pass

        return await self.dense_search(
            session=session,
            query=query,
            top_k=top_k,
            db_video_ids=db_video_ids,
            research_run_id=research_run_id,
        )


# Backward compatibility alias
PGVectorRetriever = YouTubeTranscriptRetriever

