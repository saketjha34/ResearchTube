# ResearchTube Backend Testing Guide

This document defines the testing rules, folder conventions, component-specific patterns, and commands for running the **ResearchTube** backend unit test suite (`backend/tests/`).

---

## 1. Directory Structure

The test suite mirrors `backend/app/` inside `backend/tests/`:

```text
backend/tests/
├── conftest.py                  # Shared fixtures (env defaults, anyio_backend, mock_async_session, sample schemas)
├── test_main.py                 # FastAPI app, /, /health, CORS, SelectiveGZipMiddleware, lifespan
├── agents/                      # Agent 1, Agent 2, Agent 3 unit tests
├── core/                        # config.py, limiter.py, init_db.py, logging_config.py
├── db/                          # database.py (get_db lifecycle) & SQLAlchemy model metadata/validators
├── external_service/            # duckduckgo, e2b_sandbox, email_service, github_issues_service, html_scraper
├── graph/                       # LangGraph graph, nodes, persistence
├── llm/                         # DualLLM & provider wrappers
├── prompts/                     # Base, chat, and YouTube Jinja2 templates
├── rag/                         # Base chunker, embeddings, ingestor, retriever + rag/youtube/
├── routes/                      # FastAPI route tests (auth/, chat/, feedback/, sandbox/, youtube_research/, user)
├── sandbox/                     # Python & C++ sandbox tool and route tests
├── services/                    # Business logic tests (auth/, chat/, feedback/, youtube_research/, user_service)
├── storage/                     # Generic Supabase S3 object storage client tests (supabase_storage.py)
├── tools/                       # web_search & youtube_tools
└── utils/                       # format_utils, json_utils, security_utils
```

`backend/pytest.ini` configures:
- `pythonpath = .`
- `testpaths = tests`

---

## 2. Core Testing Rules

1. **Single `conftest.py`:** Keep all shared fixtures in `backend/tests/conftest.py`. Never create a second `conftest.py` at `backend/` root.
2. **Isolated Unit Tests (No Real Network/DB/LLM Calls):** Mock PostgreSQL `AsyncSession` (`mock_async_session`), LLM providers (`DualLLM`), YouTube Data API, E2B sandboxes, SMTP, DuckDuckGo, HTML scrapers, Supabase S3 (`boto3.client`), and GitHub Issues HTTP calls (`httpx.AsyncClient`).
3. **Async Tests Use `anyio`:** Decorate async tests with `@pytest.mark.anyio` (backed by `asyncio` via the `anyio_backend` fixture in `conftest.py`). Do not use `@pytest.mark.asyncio`.
4. **Zero `RuntimeWarning`s:** Always `await` or configure `AsyncMock` properly. The suite is verified with `-W error::RuntimeWarning`.
5. **Focused & Independent Tests:** Keep each test function small and focused on one behavior or failure mode. Keep small test helpers local to each test file rather than coupling test modules together.
6. **Clean Teardown:** Whenever overriding FastAPI dependencies (`app.dependency_overrides`) or disabling rate limiting (`limiter.enabled = False`), always restore them in a `finally` block or `yield` fixture.

---

## 3. Writing Tests by Component

### A. FastAPI Routes (`tests/routes/`)
- Use `TestClient(app, raise_server_exceptions=False)` for standard JSON endpoints and `httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test")` for async / SSE streaming (`/stream`) / redirect tests (`follow_redirects=False`).
- Override `get_db`, `get_current_user`, and `get_optional_user` via `app.dependency_overrides`, and temporarily set `limiter.enabled = False`.
- Patch the underlying service method (e.g. `app.routes.auth.local_routes.local_auth_service.authenticate_user`) with `AsyncMock`.
- Verify:
  - Success status codes (`200`, `201`, `204`) and response payload shape
  - Auth enforcement (`401` when `get_current_user` is not overridden)
  - Schema validation errors (`422`)
  - Wrong HTTP methods (`405`)

### B. Services (`tests/services/`)
- Pass `mock_async_session` from `conftest.py` as `db` / `session`.
- Note: `mock_async_session.refresh` is not pre-configured as `AsyncMock` in `conftest.py`; set `mock_async_session.refresh = AsyncMock()` (or a `side_effect` that populates default `id`/`created_at` fields) in tests that trigger `await session.refresh(...)`.
- Test both happy paths and edge/error branches (`ValueError`, `HTTPException`, `IntegrityError` + `rollback()`, grace windows, empty results).

### C. Agents, Graph, LLM & Prompts (`tests/agents/`, `tests/graph/`, `tests/llm/`, `tests/prompts/`)
- Mock `DualLLM` (`ainvoke`, `astream`, `astream_raw`, `bind_tools`) and structured outputs.
- For Jinja2 prompt templates (which use `StrictUndefined`), pass all required template keys in mocked `context_chunks` / dicts.

### D. RAG & Tools (`tests/rag/`, `tests/tools/`)
- Mock `DualEmbeddingService` and `session.execute` return values for pgvector/BM25 retrieval.
- For LangChain `@tool`-decorated functions (e.g. `search_youtube`, `get_video_details`, `get_video_transcript`), invoke the underlying Python function via `.func(...)` when unit-testing directly.

### E. Core, Database & Utils (`tests/core/`, `tests/db/`, `tests/utils/`)
- Instantiate `Settings(_env_file=None, ...)` in `test_config.py` to test environment switches without reading `.env`.
- Test `get_db()` async generator yield/close lifecycle by mocking `AsyncSessionLocal`.
- Verify SQLAlchemy table names, constraints, cascades, and `@validates` hooks on ORM models without requiring a live Postgres connection.

---

## 4. Running Unit Tests

### Option A: Using Docker (Recommended)

Make sure the backend containers are running (`docker compose up -d` from `backend/`):

```bash
cd backend

# Run the entire test suite (fails on any RuntimeWarning)
docker compose exec -T api pytest -W error::RuntimeWarning

# Run a specific directory or test file
docker compose exec -T api pytest tests/routes/ -v
docker compose exec -T api pytest tests/services/auth/test_local_auth_service.py -v
docker compose exec -T api pytest tests/storage/ tests/external_service/test_github_issues_service.py tests/services/feedback/ tests/routes/feedback/ -W error::RuntimeWarning -v

# Run tests matching a keyword
docker compose exec -T api pytest -k "stream" -v
```

### Option B: Running Locally (Virtual Environment)

1. Navigate to the `backend/` directory, create a Python 3.11+ virtual environment, and activate it:

```bash
cd backend
python -m venv venv

# Windows (PowerShell):
.\venv\Scripts\Activate.ps1
# Windows (CMD):
.\venv\Scripts\activate.bat
# macOS / Linux:
source venv/bin/activate
```

2. Install all backend and test dependencies from `requirements.txt`:

```bash
pip install -r requirements.txt
```

3. Run `pytest` from the `backend/` directory (`conftest.py` automatically supplies default test env vars if `.env` is absent):

```bash
# Run the entire test suite
pytest -W error::RuntimeWarning

# Run a specific directory or file
pytest tests/services/chat/ -v
pytest tests/test_main.py -v
```
