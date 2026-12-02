"""Unit tests for app.db.models (auth, chat, user, youtube)."""

from datetime import datetime, timezone

from app.db.models.auth import (
    AuthProvider,
    OAuthAccount,
    PasswordResetToken,
    RefreshToken,
    UserAuth,
)
from app.db.models.chat import ChatMessage, ChatSession, MessageRole
from app.db.models.user import User
from app.db.models.youtube import (
    FinalReport,
    RankedResource,
    ResearchRun,
    ResearchVideo,
    ResourceEvaluation,
    ResourceRanking,
    TranscriptChunk,
    YouTubeVideo,
)


def test_user_and_auth_models_metadata():
    assert User.__tablename__ == "users"
    assert UserAuth.__tablename__ == "user_auth"
    assert OAuthAccount.__tablename__ == "oauth_accounts"
    assert RefreshToken.__tablename__ == "refresh_tokens"
    assert PasswordResetToken.__tablename__ == "password_reset_tokens"

    assert AuthProvider.LOCAL.value == "local"
    assert AuthProvider.GOOGLE.value == "google"

    user_rels = set(User.__mapper__.relationships.keys())
    assert {
        "auth",
        "oauth_accounts",
        "refresh_tokens",
        "password_reset_tokens",
        "research_runs",
        "chat_sessions",
    }.issubset(user_rels)

    oauth_constraints = {c.name for c in OAuthAccount.__table__.constraints if c.name}
    assert "uq_oauth_provider_user" in oauth_constraints


def test_chat_models_metadata():
    assert ChatSession.__tablename__ == "chat_sessions"
    assert ChatMessage.__tablename__ == "chat_messages"
    assert MessageRole.USER.value == "user"
    assert MessageRole.ASSISTANT.value == "assistant"
    assert MessageRole.SYSTEM.value == "system"

    msg_rel = ChatSession.__mapper__.relationships["messages"]
    assert "delete-orphan" in msg_rel.cascade
    assert ChatSession.__table__.c.scope_mode.default.arg == "none"


def test_youtube_models_metadata_and_published_at_validator():
    assert ResearchRun.__tablename__ == "research_runs"
    assert YouTubeVideo.__tablename__ == "youtube_videos"
    assert ResearchVideo.__tablename__ == "research_videos"
    assert TranscriptChunk.__tablename__ == "transcript_chunks"
    assert ResourceEvaluation.__tablename__ == "resource_evaluations"
    assert ResourceRanking.__tablename__ == "resource_rankings"
    assert RankedResource.__tablename__ == "ranked_resources"
    assert FinalReport.__tablename__ == "final_reports"

    assert "uq_research_video" in {c.name for c in ResearchVideo.__table__.constraints if c.name}
    assert "uq_run_video_chunk" in {c.name for c in TranscriptChunk.__table__.constraints if c.name}
    assert "uq_evaluation_research_video" in {
        c.name for c in ResourceEvaluation.__table__.constraints if c.name
    }
    assert "uq_ranked_resource_video" in {
        c.name for c in RankedResource.__table__.constraints if c.name
    }

    now = datetime(2026, 5, 1, 12, 0, tzinfo=timezone.utc)
    v = YouTubeVideo(video_id="vid1", published_at="2026-05-01T12:00:00Z")
    assert v.published_at == now

    v_date = YouTubeVideo(video_id="vid2", published_at="2026-05-01")
    assert v_date.published_at == datetime(2026, 5, 1, 0, 0)

    v_blank = YouTubeVideo(video_id="vid3", published_at="   ")
    assert v_blank.published_at is None

    v_bad = YouTubeVideo(video_id="vid4", published_at="not-a-date")
    assert v_bad.published_at is None
