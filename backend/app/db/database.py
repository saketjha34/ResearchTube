from typing import Any

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

from app.core.config import settings


def build_engine_kwargs(database_url: str, environment: str) -> dict[str, Any]:
    """
    Build SQLAlchemy async engine options tuned for dev vs serverless/pooler prod.

    - Supabase Supavisor Transaction Pooler (:6543) does not support prepared statements.
    - Serverless prod & transaction poolers use NullPool so frozen lambdas do not hold idle connections.
    """
    is_pooler = "pooler.supabase.com" in database_url or ":6543" in database_url
    use_null_pool = is_pooler or environment == "prod"

    connect_args: dict[str, Any] = {}
    if is_pooler:
        connect_args.update({
            "statement_cache_size": 0,
            "prepared_statement_cache_size": 0,
        })

    kwargs: dict[str, Any] = {"connect_args": connect_args}
    if use_null_pool:
        kwargs["poolclass"] = NullPool
    else:
        kwargs["pool_pre_ping"] = True
    return kwargs


# ============================================================
# ASYNC DATABASE ENGINE
# ============================================================

engine = create_async_engine(
    settings.runtime_database_url,
    **build_engine_kwargs(settings.runtime_database_url, settings.ENVIRONMENT),
)


# ============================================================
# SESSION
# ============================================================

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


# ============================================================
# BASE
# ============================================================

class Base(DeclarativeBase):
    pass


# ============================================================
# DATABASE DEPENDENCY
# ============================================================

async def get_db():

    async with AsyncSessionLocal() as session:

        yield session
