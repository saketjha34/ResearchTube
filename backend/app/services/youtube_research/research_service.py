"""
YoutubeResearchService - Singleton service for executing the 3-agent YouTube
research pipeline and managing the lifecycle of research runs.
"""

from __future__ import annotations

from uuid import UUID
from typing import Any

# pyrefly: ignore [missing-import]
import structlog
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.user import User
from app.db.models.youtube import ResearchRun
from app.schema.youtube import (
    ResearchAPIRequest,
    ResearchAPIResponse,
)
from app.schema.history import (
    HistoryEntry,
    HistoryListResponse,
)
from app.graph.youtube import (
    create_research_graph,
    create_research_run,
    update_research_run_status,
)
from app.services.youtube_research.history_service import history_service
from app.core.observability import build_runnable_config, build_trace_metadata



_logger = structlog.get_logger("youtube_research_service")


class YoutubeResearchService:
    """
    Singleton service managing YouTube research execution pipeline
    and research run lifecycle (queries, renames, shares, deletions).

    Usage:
        from app.services.youtube_research import youtube_research_service
        result = await youtube_research_service.run_pipeline(session, user, payload)
    """

    _instance: YoutubeResearchService | None = None

    def __new__(cls) -> YoutubeResearchService:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    # ========================================================
    # 1. RUN RESEARCH PIPELINE
    # ========================================================

    async def run_pipeline(
        self,
        session: AsyncSession,
        current_user: User,
        payload: ResearchAPIRequest,
    ) -> ResearchAPIResponse:
        """
        Run the full 3-agent ResearchTube pipeline for the authenticated user.

        - Agent 1: YouTube search + transcript collection
        - Agent 2: RAG analysis + ranking (pgvector)
        - Agent 3: Final report generation
        """

        user_id_str = str(current_user.id) if current_user and getattr(current_user, "id", None) else None

        # ----------------------------------------------------
        # CREATE RESEARCH RUN
        # ----------------------------------------------------
        try:
            run = await create_research_run(
                session=session,
                user_query=payload.query,
                video_count=payload.video_count,
                user_id=current_user.id,
            )
            await session.commit()
        except Exception as exc:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to create research run: {exc}",
            )

        run_id_str = str(run.id)

        # ----------------------------------------------------
        # RUN LANGGRAPH PIPELINE
        # ----------------------------------------------------
        try:
            graph = create_research_graph(session)
            trace_metadata = build_trace_metadata(
                user_id=current_user.id,
                username=getattr(current_user, "username", None),
                pipeline="youtube_research",
                research_run_id=run_id_str,
                requested_video_count=payload.video_count,
            )
            trace_config = build_runnable_config(
                run_name="youtube_research.pipeline",
                metadata=trace_metadata,
                tags=["pipeline:youtube_research", f"environment:{trace_metadata['environment']}"],
            )
            result = await graph.ainvoke(
                {
                    "user_query": payload.query,
                    "video_count": payload.video_count,
                    "research_run_id": run_id_str,
                },
                config=trace_config,
            )
        except Exception as exc:
            _logger.error(
                "pipeline.failed",
                run_id=run_id_str,
                user_id=user_id_str,
                exc_type=type(exc).__name__,
                exc_msg=str(exc),
            )

            try:
                await session.rollback()
                await update_research_run_status(
                    session=session,
                    run_id=run.id,
                    status="failed",
                    error=str(exc),
                )
                await session.commit()
            except Exception:
                pass

            raise HTTPException(
                status_code=500,
                detail=str(exc),
            )

        # ----------------------------------------------------
        # RETURN STRUCTURED RESPONSE
        # ----------------------------------------------------
        return ResearchAPIResponse(
            success=True,
            report=result["final_report"],
            research_result=result["research_result"],
            analysis=result["analysis"],
        )

    # ========================================================
    # 2. GET SINGLE HISTORY ENTRY
    # ========================================================

    async def get_history_entry(
        self,
        session: AsyncSession,
        run_id: UUID,
        current_user: User,
    ) -> HistoryEntry:
        """
        Return full details of a single research run belonging to the user.
        Raises 404 if not found.
        """
        result = await session.execute(
            select(ResearchRun).where(
                ResearchRun.id == run_id,
                ResearchRun.user_id == current_user.id,
            )
        )
        run = result.scalar_one_or_none()

        if run is None:
            raise HTTPException(
                status_code=404,
                detail="Research run not found.",
            )

        return await history_service.build_entry(
            session=session,
            run=run,
        )

    # ========================================================
    # 3. DELETE HISTORY ENTRY
    # ========================================================

    async def delete_history_entry(
        self,
        session: AsyncSession,
        run_id: UUID,
        current_user: User,
    ) -> dict[str, Any]:
        """
        Delete a single research run history entry belonging to the user.
        Raises 404 if not found.
        """
        result = await session.execute(
            select(ResearchRun).where(
                ResearchRun.id == run_id,
                ResearchRun.user_id == current_user.id,
            )
        )
        run = result.scalar_one_or_none()

        if run is None:
            raise HTTPException(
                status_code=404,
                detail="Research run not found.",
            )

        try:
            await session.delete(run)
            await session.commit()
        except Exception as exc:
            await session.rollback()
            raise HTTPException(
                status_code=500,
                detail=f"Failed to delete research run: {exc}",
            )

        return {
            "success": True,
            "message": "Research run deleted successfully.",
        }

    # ========================================================
    # 4. RENAME HISTORY ENTRY
    # ========================================================

    async def rename_history_entry(
        self,
        session: AsyncSession,
        run_id: UUID,
        current_user: User,
        new_query: str,
    ) -> dict[str, Any]:
        """
        Rename a single research run query for the authenticated user.
        Raises 404 if not found.
        """
        result = await session.execute(
            select(ResearchRun).where(
                ResearchRun.id == run_id,
                ResearchRun.user_id == current_user.id,
            )
        )
        run = result.scalar_one_or_none()

        if run is None:
            raise HTTPException(
                status_code=404,
                detail="Research run not found.",
            )

        try:
            run.user_query = new_query
            await session.commit()
        except Exception as exc:
            await session.rollback()
            raise HTTPException(
                status_code=500,
                detail=f"Failed to rename research run: {exc}",
            )

        return {
            "success": True,
            "message": "Research run renamed successfully.",
        }

    # ========================================================
    # 5. SHARE HISTORY ENTRY (Toggle public)
    # ========================================================

    async def share_history_entry(
        self,
        session: AsyncSession,
        run_id: UUID,
        current_user: User,
    ) -> dict[str, Any]:
        """
        Set is_public=True on a research run belonging to the user.
        Raises 404 if not found.
        """
        result = await session.execute(
            select(ResearchRun).where(
                ResearchRun.id == run_id,
                ResearchRun.user_id == current_user.id,
            )
        )
        run = result.scalar_one_or_none()

        if run is None:
            raise HTTPException(
                status_code=404,
                detail="Research run not found.",
            )

        try:
            run.is_public = True
            await session.commit()
        except Exception as exc:
            await session.rollback()
            raise HTTPException(
                status_code=500,
                detail=f"Failed to share research run: {exc}",
            )

        return {
            "success": True,
            "message": "Research run is now public.",
            "is_public": True,
        }

    # ========================================================
    # 6. GET SHARED (PUBLIC) HISTORY ENTRY
    # ========================================================

    async def get_shared_history_entry(
        self,
        session: AsyncSession,
        run_id: UUID,
    ) -> HistoryEntry:
        """
        Return the full details of a public research run.
        Raises 404 if not found or not marked public.
        """
        result = await session.execute(
            select(ResearchRun).where(
                ResearchRun.id == run_id,
                ResearchRun.is_public == True,
            )
        )
        run = result.scalar_one_or_none()

        if run is None:
            raise HTTPException(
                status_code=404,
                detail="Research run not found or not public.",
            )

        return await history_service.build_entry(session=session, run=run)

    # ========================================================
    # 7. GET USER HISTORY (PAGINATED)
    # ========================================================

    async def get_user_history(
        self,
        session: AsyncSession,
        user_id: UUID,
        page: int = 1,
        page_size: int = 20,
        archived: bool = False,
    ) -> HistoryListResponse:
        """
        Return paginated history entries for user, newest first.
        Delegates to history_service.
        """
        return await history_service.get_user_history(
            session=session,
            user_id=user_id,
            page=page,
            page_size=page_size,
            archived=archived,
        )

    # ========================================================
    # 8. TOGGLE PIN HISTORY ENTRY
    # ========================================================

    async def pin_history_entry(
        self,
        session: AsyncSession,
        run_id: UUID,
        current_user: User,
    ) -> dict[str, Any]:
        """
        Toggle the is_pinned status of a user's research run.
        """
        result = await session.execute(
            select(ResearchRun).where(
                ResearchRun.id == run_id,
                ResearchRun.user_id == current_user.id,
            )
        )
        run = result.scalar_one_or_none()

        if run is None:
            raise HTTPException(
                status_code=404,
                detail="Research run not found.",
            )

        run.is_pinned = not bool(getattr(run, "is_pinned", False))
        try:
            await session.commit()
        except Exception as exc:
            await session.rollback()
            raise HTTPException(
                status_code=500,
                detail=f"Failed to update pin status: {exc}",
            )

        return {
            "run_id": str(run.id),
            "is_pinned": run.is_pinned,
            "message": "Research run pinned successfully." if run.is_pinned else "Research run unpinned successfully.",
        }

    # ========================================================
    # 9. TOGGLE ARCHIVE HISTORY ENTRY
    # ========================================================

    async def archive_history_entry(
        self,
        session: AsyncSession,
        run_id: UUID,
        current_user: User,
    ) -> dict[str, Any]:
        """
        Toggle the is_archived status of a user's research run.
        """
        result = await session.execute(
            select(ResearchRun).where(
                ResearchRun.id == run_id,
                ResearchRun.user_id == current_user.id,
            )
        )
        run = result.scalar_one_or_none()

        if run is None:
            raise HTTPException(
                status_code=404,
                detail="Research run not found.",
            )

        run.is_archived = not bool(getattr(run, "is_archived", False))
        try:
            await session.commit()
        except Exception as exc:
            await session.rollback()
            raise HTTPException(
                status_code=500,
                detail=f"Failed to update archive status: {exc}",
            )

        return {
            "run_id": str(run.id),
            "is_archived": run.is_archived,
            "message": "Research run archived successfully." if run.is_archived else "Research run unarchived successfully.",
        }


# Singleton instance
youtube_research_service = YoutubeResearchService()
