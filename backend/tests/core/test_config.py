"""Unit tests for app.core.config."""

import pytest

from app.core.config import Settings


def _base_kwargs(**overrides):
    data = {
        "GEMINI_API_KEY": "g-key",
        "YOUTUBE_API_KEY": "y-key",
        "DATABASE_URL": "postgresql://postgres:postgres@localhost:5432/research?ssl=false",
        "JWT_SECRET_KEY": "test-secret-key-at-least-32-chars",
        "GOOGLE_CLIENT_ID": "cid",
        "GOOGLE_CLIENT_SECRET": "csec",
        "_env_file": None,
    }
    data.update(overrides)
    return data


def test_runtime_database_url_dev_and_prod():
    dev_settings = Settings(**_base_kwargs(ENVIRONMENT="dev"))
    assert dev_settings.runtime_database_url == "postgresql+asyncpg://postgres:postgres@localhost:5432/research"

    prod_missing = Settings(**_base_kwargs(ENVIRONMENT="prod", PROD_DATABASE_URL=None))
    with pytest.raises(ValueError, match="PROD_DATABASE_URL"):
        _ = prod_missing.runtime_database_url

    prod_supabase = Settings(
        **_base_kwargs(
            ENVIRONMENT="prod",
            PROD_DATABASE_URL="postgresql://postgres:secret@db.nkinzcrzcnuvqxtncefs.supabase.co:5432/postgres?ssl=false",
        )
    )
    url = prod_supabase.runtime_database_url
    assert url.startswith("postgresql+asyncpg://")
    assert "aws-0-ap-northeast-1.pooler.supabase.com:6543" in url
    assert "ssl=false" not in url


def test_runtime_frontend_url_dev_and_prod():
    dev_settings = Settings(**_base_kwargs(ENVIRONMENT="dev", FRONTEND_URL_DEV="http://localhost:5173"))
    assert dev_settings.runtime_frontend_url == "http://localhost:5173"

    prod_missing = Settings(**_base_kwargs(ENVIRONMENT="prod", FRONTEND_URL_PROD=None))
    with pytest.raises(ValueError, match="FRONTEND_URL_PROD"):
        _ = prod_missing.runtime_frontend_url

    prod_ok = Settings(**_base_kwargs(ENVIRONMENT="prod", FRONTEND_URL_PROD="https://app.example.com"))
    assert prod_ok.runtime_frontend_url == "https://app.example.com"
