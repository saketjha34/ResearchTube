# ResearchTube Backend API Engine

Welcome to the backend server engine of **ResearchTube** an automated, multi agent research pipeline and conversational intelligence platform. The engine crawls YouTube, extracts transcripts through a resilient 3-layer proxy mesh, embeds chunks into PostgreSQL utilizing `pgvector` alongside full-text lexical indexing (`tsvector`), evaluates content via **Hybrid Search (BM25 + Dense Vectors via Reciprocal Rank Fusion)**, synthesizes publication-grade technical markdown reports, and streams real-time RAG-grounded discussions via Server-Sent Events (SSE).

This document covers the architectural design, database schemas, agent workflows, hybrid retrieval mechanics, conversational streaming engine, tool implementations, and comprehensive setup instructions.

### Core Documentation Links

* **[Environment Configuration Guide (ENV_SETUP.md)](ENV_SETUP.md)** — Step-by-step instructions for acquiring API keys (Google Gemini, YouTube Data v3, Google OAuth, OpenAI, E2B, Firecrawl, Gmail SMTP, Supabase S3, and GitHub Issues), configuring `.env` from [`.env.example`](.env.example), setting up JWT secrets, local/Supabase database URLs, and proxy credentials.
* **[Database Migrations Guide (MIGRATIONS.md)](MIGRATIONS.md)** — Operational reference for managing Alembic migrations with asynchronous SQLAlchemy (`asyncpg`) across dual workmodes (`dev` and `prod`), including Supabase connection pooler configurations.
* **[Backend Testing Guide (TESTING.md)](TESTING.md)** — Unit testing rules, folder conventions, component-by-component testing patterns, and commands to run `pytest` via Docker or locally.
* **[LangSmith Observability Guide](LANGSMITH_OBSERVABILITY.md)** — Optional, fail-open per-user research/chat tracing, full LangGraph execution visibility, RAG outputs, environment configuration, privacy controls, Vercel deployment refresh, filtering, and validation.

### Project Architecture & Design Docs

* **[System Architecture & Specs (docs/ARCHITECTURE.md)](../docs/ARCHITECTURE.md)** — Complete High-Level System Design ([`hld.png`](../docs/static/images/hld.png) / [`ResearchTube AI.excalidraw`](../docs/ResearchTube%20AI.excalidraw)), Auth Service flowcharts & sequence diagrams, 7-node YouTube Research pipeline, Chat Service, and Hybrid RAG architecture.
* **[Database Design (docs/DATABASE-DESIGN.md)](../docs/DATABASE-DESIGN.md)** — Complete 15-table **PostgreSQL 16 + `pgvector`** schema documentation, Mermaid ER diagram, and architectural decisions.
* **[Frontend Architecture (docs/FRONTEND.md)](../docs/FRONTEND.md)** — React 19 + TypeScript + Vite SPA structure, library rationale, JWT auto-refresh queue, and SSE streaming workflows.

> **Quick Environment Setup:** Copy [`.env.example`](.env.example) to `.env` (`cp .env.example .env`) and follow [ENV_SETUP.md](ENV_SETUP.md) to populate required keys before starting Docker Compose or running Alembic migrations.

### High-Level System Design

![High-Level System Design](../docs/static/images/hld.png)

---

## System Architecture & Tech Stack

The backend is built as an asynchronous Python application using a modern enterprise stack:

*   **API Framework:** `FastAPI` (asynchronous ASGI routing, dependency injection, automatic OpenAPI/Swagger documentation).
*   **Agentic Orchestration:** `LangGraph` (state-machine workflow definition, message handling, and execution checkpoints).
*   **Dual Intelligence Engines:**
    *   **Autonomous Research Pipeline:** 7-Node LangGraph DAG orchestrating 3 specialized agents to crawl, evaluate, and synthesize research reports.
    *   **Conversational Video RAG Assistant:** Multi-turn chat engine with dynamic scoping (`video`, `run`, `none`), session history buffering, and token-by-token SSE streaming.
*   **Hybrid Retrieval Engine:**
    *   **Dense Vectors:** PostgreSQL `pgvector` extension computing Cosine Distance (`<=>`) over 768-dimensional embeddings.
    *   **Sparse Lexical:** PostgreSQL native Full-Text Search with `tsvector`, Generalized Inverted Index (`GIN`), and Cover Density ranking (`ts_rank_cd`).
    *   **Rank Fusion:** Reciprocal Rank Fusion (`RRF`, $k=60$) combining semantic understanding with exact code/keyword matching.
*   **Embeddings & LLMs:**
    *   **DualEmbeddingService:** Resilient multi-provider embedding generator utilizing OpenAI `text-embedding-3-small` (primary) and Google `text-embedding-004` (fallback).
    *   **Language Models:** Google `Gemini 3.5 Flash` via `google-genai` with fallback support for OpenAI GPT-4o-mini.
*   **Object Relational Mapper:** `SQLAlchemy 2.0` (asynchronous engine using modern mapped columns typing).
*   **Database Migrations:** `Alembic` configured for asyncpg with dual workmode targeting (`-x env=dev` and `-x env=prod`).
*   **Security & Protection:** `slowapi` (FastAPI rate limiter implementing token bucket algorithms) and `pwdlib[argon2]` (secure credential hashing).
*   **Session Management:** JWT Access Tokens (30m) paired with SHA-256 hashed sliding Refresh Tokens (7–10 days).
*   **Observability:** `structlog` (structured JSON logging optimized for GCP Cloud Logging).
*   **Efficiency:** `GZipMiddleware` (response compression cutting payload size by ~70% on large requests).


## Multi-Agent Graph Orchestration (7-Node LangGraph DAG)

The research pipeline uses a state-machine architecture managed by `LangGraph` in [`youtube_graph.py`](file:///c:/Saket/Projects/ResearchTube/backend/app/graph/youtube_graph.py).

```mermaid
flowchart LR
    Start([User Query]) --> N1["Node 1: Validator\n(Sanitize Query & Quotas)"]
    N1 --> N2["Node 2: Query Planner\n(Agent 1: 3-5 Sub-queries)"]
    N2 --> N3["Node 3: YouTube Proxy Scraper\n(Agent 1: 3-Layer Proxy Mesh)"]
    N3 --> N4["Node 4: Transcript Chunker & Ingest\n(Sliding Window: W=1000, O=150)"]
    N4 --> N5["Node 5: Hybrid RAG Evaluator\n(Agent 2: Dense + BM25 Scoring)"]
    N5 --> N6["Node 6: Synthesizer Engine\n(Agent 3: Markdown & Knowledge Graph)"]
    N6 --> N7["Node 7: Transactional Persistence\n(PostgreSQL Atomic Commit)"]
    N7 --> End([Publication-Ready Report & 2D Graph])

    classDef agent fill:#161616,stroke:#3b82f6,stroke-width:1.5px,color:#ffffff;
    classDef node fill:#111111,stroke:#262626,stroke-width:1px,color:#cccccc;
    class N2,N3,N5,N6 agent;
    class N1,N4,N7 node;
```

### The State Machine (`ResearchState`)

The state dictionary accumulates results as the execution moves between nodes:

```python
class ResearchState(TypedDict):
    user_query: str                  # Raw input search term
    video_count: int                 # Target video count (default: 3)
    research_run_id: str             # DB UUID string
    research_result: ResearchResult  # Agent 1 crawled data output
    video_id_map: dict[str, str]     # YouTube ID -> DB UUID mapping
    analysis: list[VideoEvaluation]  # Agent 2 scoring outputs
    final_report: str                # Agent 3 synthesized report
```

### Node Execution Steps

*   **Node 1: Validator & Rate Limiter**
    *   *Action:* Validates input query syntax, checks authenticated user quota, and initializes database run record with status `researching`.
*   **Node 2: Agent 1 (Query Planner)**
    *   *Agent:* [`youtube_research_agent.py`](file:///c:/Saket/Projects/ResearchTube/backend/app/agents/youtube_research_agent.py)
    *   *Action:* Deconstructs the research topic into 3–5 targeted sub-queries optimized for technical depth, architectural overviews, and implementation tutorials.
*   **Node 3: Agent 1 (YouTube Scraper & Proxy Mesh)**
    *   *Agent:* [`youtube_tools.py`](file:///c:/Saket/Projects/ResearchTube/backend/app/tools/youtube_tools.py)
    *   *Action:* Dispatches API searches and extracts video transcripts via a 3-layer proxy resilience mesh (Webshare residential pool, environment proxies, sequential language fallbacks).
*   **Node 4: Ingest & Sliding Window Chunker**
    *   *Action:* Splits raw transcripts into 1,000-character windows with a 150-character overlap, generates 768-dimensional dense vectors via `DualEmbeddingService`, builds `tsvector` lexical tokens, and persists them into `transcript_chunks`.
*   **Node 5: Agent 2 (Hybrid RAG Evaluator)**
    *   *Agent:* [`youtube_context_analysis_agent.py`](file:///c:/Saket/Projects/ResearchTube/backend/app/agents/youtube_context_analysis_agent.py)
    *   *Action:* Queries PostgreSQL using `YouTubeTranscriptRetriever` (combining dense vector cosine distance and lexical BM25 via RRF), grades each video on relevance, technical depth, pros, cons, and key takeaways.
*   **Node 6: Agent 3 (Synthesis & Reporting)**
    *   *Agent:* [`youtube_final_report_agent.py`](file:///c:/Saket/Projects/ResearchTube/backend/app/agents/youtube_final_report_agent.py)
    *   *Action:* Analyzes all scored video summaries, relevance matrices, and user questions. Synthesizes a structured technical markdown report and constructs the 2D interactive knowledge graph nodes.
*   **Node 7: Transactional Persistence**
    *   *Action:* Writes Markdown to `final_reports`, records `resource_evaluations` and `resource_rankings`, and marks `research_runs.status = "completed"` in a single atomic database commit.

---

## Conversational Video RAG Chat Engine & Streaming Architecture

ResearchTube includes a conversational intelligence engine that allows users to ask questions grounded directly in researched YouTube video transcripts with source citations and real-time Server-Sent Events (SSE) streaming.

### Sequence Flow Diagram

```mermaid
sequenceDiagram
    autonumber
    actor User as User (React 19 SPA)
    participant ChatAPI as FastAPI (/chat/sessions)
    participant Scope as Scope Resolver
    participant History as Session History Buffer
    participant Hybrid as Hybrid Retriever (RRF)
    participant PG as PostgreSQL (pgvector + GIN)
    participant LLM as Google Gemini / OpenAI
    participant DB as chat_messages DB

    User->>ChatAPI: POST /chat/sessions/{id}/messages/stream (prompt, scope_mode, video_id)
    ChatAPI->>Scope: Resolve Scope (Single Video / Research Run / General)
    ChatAPI->>History: Load last N conversation turns from chat_messages
    
    par Dual Retrieval Phase
        ChatAPI->>Hybrid: Dense Vector Search (Cosine Distance <=>)
        Hybrid->>PG: Query HNSW vector index with query embedding
        PG-->>Hybrid: Top-K dense chunk candidates
    and
        ChatAPI->>Hybrid: Sparse Lexical Search (PostgreSQL BM25)
        Hybrid->>PG: Query tsvector GIN index with plainto_tsquery / websearch
        PG-->>Hybrid: Top-K lexical chunk candidates
    end

    Hybrid->>Hybrid: Reciprocal Rank Fusion (RRF): RRF(d) = ∑ 1 / (60 + rank(d))
    Hybrid-->>ChatAPI: Calibrated, reranked transcript chunks with timestamps

    ChatAPI->>LLM: Stream prompt (System Instructions + History + Grounded Chunks + Query)
    
    loop Server-Sent Events (SSE) Stream
        LLM-->>ChatAPI: Streaming token chunks
        ChatAPI-->>User: event: delta\ndata: {"text": "..."}
    end

    ChatAPI->>DB: Persist User Message & Assistant Response with Source Provenance
    ChatAPI-->>User: event: done\ndata: {"sources": [...], "message_id": "..."}
```

### Scope Resolution Modes

The chat engine supports three retrieval scopes defined in `scope_mode`:

1.  **`video` (Single Video Scope):** Retrieval is strictly bounded to `video_id`. Answers reference only the specified YouTube video with second-level timestamp anchors.
2.  **`run` (Research Run Scope):** Retrieval searches across all videos gathered during a specific research run (`research_run_id`), synthesizing cross-video insights.
3.  **`none` (General Library Scope):** Retrieval queries across all user-researched videos in the library, or acts as a general AI assistant when no matches are found.

### Server-Sent Events (SSE) Protocol

Streaming endpoints yield structured events:

| Event Type | Payload Content | Purpose |
| :--- | :--- | :--- |
| `event: user` | `{"id": "...", "content": "..."}` | Confirms user message persistence in DB |
| `event: sources` | `[{"chunk_id": "...", "title": "...", "start_time": 120, ...}]` | Grounded transcript evidence snippets |
| `event: delta` | `{"text": "..."}` | Real-time token delta generated by LLM |
| `event: done` | `{"id": "...", "content": "...", "sources": [...]}` | Final assistant message record with metadata |
| `event: error` | `{"message": "..."}` | Runtime execution exception reporting |

---

## Hybrid Retrieval Engine (BM25 + pgvector + RRF)

Traditional vector search excels at high-level semantic abstractions but often struggles with exact code identifiers, CLI flags (e.g. `--build`, `alembic upgrade head`), and technical terminology. Conversely, pure keyword search fails on paraphrasing, conceptual inquiries, and synonyms.

ResearchTube implements **Hybrid Search** combining dense vector semantics with sparse full-text lexical matching via **Reciprocal Rank Fusion (RRF)**:

```mermaid
flowchart TD
    Q["User Query: 'How to configure docker proxy mesh?'"]

    subgraph DenseBranch["DENSE VECTOR BRANCH (Semantic Concepts)"]
        Emb["DualEmbeddingService\n(Generates 768-dim Vector)"]
        HNSW["PostgreSQL pgvector Query\nORDER BY embedding <=> query_vec LIMIT 20"]
        DenseList["Dense Ranked List\n[Rank 1, Rank 2, ... Rank 20]"]
        Emb --> HNSW --> DenseList
    end

    subgraph SparseBranch["SPARSE LEXICAL BRANCH (Exact Keywords & Code)"]
        FTS["PostgreSQL Full-Text Search\nwebsearch_to_tsquery('english', query)"]
        GIN["PostgreSQL GIN Index Scan\nORDER BY ts_rank_cd(search_vector, query) LIMIT 20"]
        SparseList["Sparse Ranked List\n[Rank 1, Rank 2, ... Rank 20]"]
        FTS --> GIN --> SparseList
    end

    DenseList --> RRFMerge["RECIPROCAL RANK FUSION (RRF Engine)\nRRF_score(d) = ∑ 1 / (60 + rank_m(d))"]
    SparseList --> RRFMerge

    RRFMerge --> Calibrate["Calibrated Similarity Score Normalization"]
    Calibrate --> FinalTopK["Top-K Calibrated Evidence Chunks\n(Passed to LLM with Timestamp Anchors)"]
```

### Mathematical Formulation

Given a document $d$, dense rank $r_{\text{dense}}(d)$, and lexical rank $r_{\text{sparse}}(d)$, the RRF score is defined as:

$$RRF(d) = \sum_{m \in \{\text{dense}, \text{sparse}\}} \frac{1}{k + r_m(d)}$$

where $k = 60$ is the standard smoothing constant. To maintain backward compatibility with downstream similarity filters, the fused score is normalized into a calibrated $[0, 1]$ interval:

$$\text{Similarity}_{\text{calibrated}} = 0.50 + 0.35 \times \left(1.0 - \frac{\text{rank}_{\text{fused}} - 1}{K_{\text{candidates}}}\right)$$

---

## Tool-Calling Proxy Pipeline

Outbound YouTube API and scraper requests are routed through a proxy-aware factory class in [`youtube_tools.py`](file:///c:/Saket/Projects/ResearchTube/backend/app/tools/youtube_tools.py) to resolve IP blockages:

1.  **Webshare Residential Proxy Config:** Automatically instantiates `WebshareProxyConfig` if credentials exist in the environment variables.
2.  **Generic Proxy Config:** Dynamically injects proxy credentials and URL hosts into system `HTTP_PROXY`, `HTTPS_PROXY`, `http_proxy`, and `https_proxy` environment variables to force underlying HTTP clients (like `httpx` or `requests`) through the custom network route.
3.  **Language Tier Fallbacks:** Scrapes transcripts sequentially through primary English (`en`), english regional variants (`en-US`, `en-IN`, etc.), popular languages (`hi`, `es`, `fr`), and finally retrieves any available auto-generated tag to prevent empty data returns.

---

## Router Registry & Middleware

### Core Middlewares
*   **Rate Limiting (`SlowAPI`):** Managed using the decoded JWT payload `user_id` when authenticated (guaranteeing fair-use across multiple browser sessions) and client IP for public endpoints.
*   **Selective GZip Compression (`SelectiveGZipMiddleware`):** Configured with `minimum_size=1000` to compress large history response buffers by ~70%, while automatically bypassing `/stream` Server-Sent Events (SSE) endpoints.
*   **Session Middleware (`SessionMiddleware`):** Stores short-lived signed session cookies required by Authlib for Google OAuth2 CSRF `state` validation.
*   **Structured Logger Middleware (`structlog`):** Logs every API response with HTTP verb, URL path, response status, and processing duration in milliseconds.

### API Endpoints

| Verb | Path | Protected? | Rate Limit | Purpose |
|---|---|---|---|---|
| **GET** | `/` | No | — | API root status |
| **GET** | `/health` | No | — | Service health check |
| **POST** | `/auth/register` | No | `5 / hour` | Local account creation |
| **POST** | `/auth/login` | No | `10 / minute` | JWT authentication token exchange |
| **POST** | `/auth/refresh` | No | `60 / minute` | Rotate JWT access and sliding refresh tokens (30s grace window) |
| **POST** | `/auth/logout` | No | `20 / minute` | Revoke active refresh token |
| **POST** | `/auth/forgot-password` | No | `5 / minute` | Send single-use password reset email via SMTP |
| **GET** | `/auth/verify-reset-token` | No | `20 / minute` | Validate password reset token & return masked email |
| **POST** | `/auth/reset-password` | No | `10 / minute` | Confirm identity, update password & revoke active sessions |
| **GET** | `/auth/google` | No | `10 / minute` | Initiates Google OAuth2 redirection |
| **GET** | `/auth/google/callback` | No | — | Handles Google OAuth2 code exchange & issues JWT pair |
| **GET** | `/auth/me` | Yes | `60 / minute` | Retrieve profile metadata |
| **PATCH** | `/auth/me` | Yes | `10 / minute` | Update profile details (`full_name`, `username`) |
| **POST** | `/auth/change-password` | Yes | `5 / minute` | Update local account credentials |
| **POST** | `/youtube/research` | Yes | `5 / minute` | Start 7-node LangGraph multi-agent research pipeline |
| **GET** | `/youtube/history` | Yes | `60 / minute` | Paginated research run history list |
| **GET** | `/youtube/history/{run_id}` | Yes | `60 / minute` | Fetch details of a single research run |
| **DELETE** | `/youtube/history/{run_id}` | Yes | `20 / minute` | Remove a history record |
| **PATCH** | `/youtube/history/{run_id}/rename` | Yes | `20 / minute` | Rename `user_query` title of a run |
| **PATCH** | `/youtube/history/{run_id}/share` | Yes | `10 / minute` | Toggle public/private report visibility |
| **PATCH** | `/youtube/history/{run_id}/pin` | Yes | `20 / minute` | Toggle pinned state on a research run |
| **PATCH** | `/youtube/history/{run_id}/archive` | Yes | `20 / minute` | Toggle archived state on a research run |
| **GET** | `/youtube/shared/{run_id}` | No | `30 / minute` | Retrieve public shared research report |
| **GET** | `/chat/greeting` | No | `60 / minute` | Personalized welcome greeting for chat UI |
| **GET** | `/chat/available-videos` | Yes | `30 / minute` | List user's researched videos for chat scope picker |
| **POST** | `/chat/sessions` | Yes | `20 / minute` | Create new conversational RAG thread |
| **GET** | `/chat/sessions` | Yes | `60 / minute` | List user conversation threads (with scope badges) |
| **GET** | `/chat/sessions/{session_id}` | Yes | `60 / minute` | Fetch session details and complete message history |
| **DELETE** | `/chat/sessions/{session_id}` | Yes | `20 / minute` | Delete conversation and cascade messages |
| **PATCH** | `/chat/sessions/{session_id}/rename` | Yes | `30 / minute` | Rename a chat session |
| **PATCH** | `/chat/sessions/{session_id}/pin` | Yes | `30 / minute` | Pin or unpin a chat session |
| **PATCH** | `/chat/sessions/{session_id}/archive` | Yes | `30 / minute` | Archive or unarchive a chat session |
| **PATCH** | `/chat/sessions/{session_id}/scope` | Yes | `30 / minute` | Dynamically update active `none` / `video` / `all` scope |
| **POST** | `/chat/sessions/{session_id}/messages` | Yes | `15 / minute` | Send message and receive RAG-grounded reply (REST) |
| **POST** | `/chat/sessions/{session_id}/messages/stream` | Yes | `15 / minute` | Send message and stream reply via Server-Sent Events (SSE) |
| **POST** | `/chat/sessions/{session_id}/share` | Yes | `20 / minute` | Generate public share link for chat session |
| **DELETE** | `/chat/sessions/{session_id}/share` | Yes | `20 / minute` | Revoke public access token for chat session |
| **GET** | `/chat/share/{share_token}` | No | `60 / minute` | View publicly shared conversation thread |
| **POST** | `/chat/share/{share_token}/fork` | Yes | `10 / minute` | Fork public conversation into user's account |
| **POST** | `/sandbox/python/execute` | No | `30 / minute` | Execute Python code in isolated E2B micro-VM |
| **POST** | `/sandbox/python/stream` | No | `30 / minute` | Stream Python sandbox execution via SSE |
| **POST** | `/sandbox/cpp/execute` | No | `30 / minute` | Compile & execute C++20 code in isolated E2B micro-VM |
| **POST** | `/sandbox/cpp/stream` | No | `30 / minute` | Stream C++20 sandbox execution via SSE |
| **GET** | `/user/stats` | Yes | `30 / minute` | Aggregate unified research & chat intelligence statistics |
| **DELETE** | `/user/account` | Yes | `3 / hour` | Permanently delete user profile and all associated data |
| **GET** | `/feedback/options` | No | `60 / minute` | Retrieve feedback dropdown options & attachment limits |
| **POST** | `/feedback/tickets` | Yes | `10 / minute` | Submit a bug report or feedback ticket with optional Supabase S3 attachments |
| **GET** | `/feedback/tickets` | Yes | `60 / minute` | List authenticated user's feedback tickets (with concurrent GitHub pull-sync) |
| **GET** | `/feedback/tickets/{ticket_id}` | Yes | `60 / minute` | Get ticket details, attachments, and replies (with GitHub pull-sync) |
| **DELETE** | `/feedback/tickets/{ticket_id}` | Yes | `20 / minute` | Delete ticket from dashboard & clean up Supabase S3 attachments |
| **POST** | `/feedback/tickets/{ticket_id}/comments` | Yes | `20 / minute` | Add a follow-up comment (synced to GitHub; blocked if resolved/closed) |
| **PATCH** | `/feedback/tickets/{ticket_id}/close` | Yes | `20 / minute` | User self-close ticket (syncs closed state to GitHub Issue) |
| **PATCH** | `/feedback/tickets/{ticket_id}/reopen` | Yes | `20 / minute` | Reopen a resolved or closed ticket (syncs open state to GitHub Issue) |
| **POST** | `/feedback/webhooks/github` | HMAC | — | Receive signed GitHub `issues` & `issue_comment` webhook events |

---

## Configuration & Environment Setup (ENV_SETUP.md)

All credentials, database URLs, and operational switches are managed via environment variables located in `backend/.env`.

For a full step-by-step walkthrough covering how to generate each third-party key, see the dedicated guide:  
**[Environment Configuration Guide (ENV_SETUP.md)](ENV_SETUP.md)**.

### Core Environment Variables Reference

| Variable | Required? | Purpose & Constraints |
|---|---|---|
| `GEMINI_API_KEY` | Required | API key from Google AI Studio for Gemini 3.5 Flash and text-embedding-004 |
| `YOUTUBE_API_KEY` | Required | Google Cloud Console YouTube Data v3 API key for video search & metadata |
| `DATABASE_URL` | Required | PostgreSQL connection URL with asyncpg (`postgresql+asyncpg://...`) |
| `ENVIRONMENT` | Required | Operating environment switch (`dev` for local Docker, `prod` for cloud) |
| `JWT_SECRET_KEY` | Required | 256-bit cryptographically secure secret used for signing JWT tokens |
| `GOOGLE_CLIENT_ID` | Required | Google Cloud OAuth 2.0 Web Client ID for Google login |
| `GOOGLE_CLIENT_SECRET` | Required | Google Cloud OAuth 2.0 Client Secret |
| `PROD_DATABASE_URL` | Prod only | Remote PostgreSQL pooler connection URL (Supabase port 6543) |
| `FRONTEND_URL_PROD` | Prod only | Canonical URL of deployed frontend for CORS whitelist verification |
| `OPENAI_API_KEY` | Recommended | Primary OpenAI LLM & `text-embedding-3-small` embeddings (falls back to Gemini) |
| `E2B_API_KEY` | Optional | E2B Cloud Micro-VM key for isolated Python & C++20 sandbox execution |
| `FIRECRAWL_API_KEY` | Optional | Firecrawl key for deep web page scraping in Live Web Search |
| `SMTP_USER` / `SMTP_PASSWORD` | Optional | Gmail / SMTP credentials for password reset emails |
| `YOUTUBE_PROXY_URL` | Prod only | Residential/datacenter proxy endpoint to avoid YouTube cloud IP blocks |
| `WEBSHARE_PROXY_USERNAME` | Optional | Webshare residential rotating proxy username |
| `WEBSHARE_PROXY_PASSWORD` | Optional | Webshare residential rotating proxy password |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Optional | Lifetime of JWT access tokens in minutes (default: `1440`) |
| `REFRESH_TOKEN_EXPIRE_DAYS` | Optional | Sliding lifetime of refresh tokens in days (default: `7`) |
| `LANGSMITH_TRACING` | Optional | Explicit LangSmith opt-in; defaults to `false` and remains fail-open |
| `LANGSMITH_API_KEY` | Only when tracing | Tracing-only key stored as a local/Vercel secret; omit when disabled |
| `LANGSMITH_PROJECT` | Optional | Environment-specific project such as `researchtube-local` or `researchtube-production` |
| `LANGSMITH_AGENT_ENVIRONMENT` | Optional | Trace environment label: `local`, `staging`, or `production` |
| `LANGSMITH_ENDPOINT` | Optional | Regional ingestion endpoint; this deployment uses `https://apac.api.smith.langchain.com` |
| `LANGSMITH_TRACING_SAMPLING_RATE` | Optional | Export fraction from `0.0` through `1.0`; defaults to `1.0` |

### Quick Environment Initialization
```bash
cp .env.example .env
# Populate GEMINI_API_KEY, YOUTUBE_API_KEY, GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, and JWT_SECRET_KEY
```

### Optional LangSmith tracing

LangSmith is not required for any application feature. With
`LANGSMITH_TRACING=false` or a missing/blank `LANGSMITH_API_KEY`, the backend
creates no LangSmith client or callbacks and makes no LangSmith requests. Enabled
tracing is also fail-open: initialization, callback, span, export, and flush
failures produce warnings without failing research or chat.

Local APAC setup:

```env
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=lsv2_your_tracing_only_key
LANGSMITH_PROJECT=researchtube-local
LANGSMITH_AGENT_ENVIRONMENT=local
LANGSMITH_ENDPOINT=https://apac.api.smith.langchain.com
LANGSMITH_TRACING_SAMPLING_RATE=1.0
```

Docker loads `.env` when it creates the container. Recreate—not merely restart—the
API after changing tracing variables:

```bash
docker compose up -d --force-recreate api
```

For Vercel Production, configure the same variables in the **backend** project,
change the project/environment values to `researchtube-production` and
`production`, and redeploy. The backend CD workflow pulls Production values with
`vercel pull`; no LangSmith GitHub Actions secret is needed. Vercel variable
changes do not affect an already-created deployment, and refreshing the browser
does not reload them.

See **[LangSmith Observability](langsmith_obseravlity.md)** and the detailed
**[environment guide](ENV_SETUP.md#optional-langsmith-observability)** for key
types, regions, filtering, key rotation, verification, and troubleshooting.

---

## Database Migrations with Alembic (MIGRATIONS.md)

Database schema migrations are orchestrated through Alembic, configured with asynchronous SQLAlchemy 2.0 (`asyncpg`) and native `pgvector` extension awareness.

For complete migration instructions, dual-environment workflows, and rollback procedures, refer to:  
**[Database Migrations Guide (MIGRATIONS.md)](MIGRATIONS.md)**.

### Dual Workmode Architecture
Alembic inspects the `-x env=<mode>` command-line argument (falling back to `ENVIRONMENT` in `.env`) to select the target database:

*   **Development (`-x env=dev`):** Connects to `DATABASE_URL` targeting the local Docker PostgreSQL database.
*   **Production (`-x env=prod`):** Connects to `PROD_DATABASE_URL` targeting remote hosted PostgreSQL (Supabase, Neon, RDS).

### Supabase & PgBouncer Pooler Support
When targeting Supabase connection poolers on transaction port `6543`, `alembic/env.py` automatically injects `statement_cache_size = 0` to prevent PgBouncer prepared-statement collisions.

### Common Migration Commands

```bash
# Check current migration revision
docker compose exec api alembic -x env=dev current

# Apply pending migrations (Development via Docker)
docker compose exec api alembic -x env=dev upgrade head

# Apply pending migrations (Production via host environment)
alembic -x env=prod upgrade head

# Generate a new auto-detected migration from SQLAlchemy model changes
docker compose exec api alembic -x env=dev revision --autogenerate -m "describe_schema_change"

# Stamp existing database schema as up-to-date (useful if tables already exist)
docker compose exec api alembic -x env=dev stamp head
```

---

## Running Locally

Follow this systematic setup guide to run the backend service on your local workstation.

### Step 1: Configure Environment Variables
Copy the template configuration file and supply the required API credentials as documented in [ENV_SETUP.md](ENV_SETUP.md):
```bash
cp .env.example .env
```

### Step 2: Initialize Database & Run Migrations
Synchronize your database schema with the latest migration revisions as documented in [MIGRATIONS.md](MIGRATIONS.md):
```bash
# If using Docker Compose:
docker compose up -d db
docker compose exec api alembic -x env=dev upgrade head

# If running directly on host:
alembic -x env=dev upgrade head
```

---

### Option A: Run via Docker Compose (Recommended)

1.  **Build and Start:**
    Start the Postgres database with pgvector and the FastAPI container in detached mode:
    ```bash
    docker compose up --build -d
    ```
2.  **Verify Status:**
    Ensure both containers are online:
    ```bash
    docker compose ps
    ```
3.  **Inspect Logs:**
    View container standard output (formatted as structured JSON):
    ```bash
    docker compose logs -f api
    ```
4.  **Access Interactive Docs:**
    * API Root: `http://localhost:8000`
    * Swagger UI Docs: `http://localhost:8000/docs`
    * Health Status: `http://localhost:8000/health`

---

### Option B: Run Locally (Bare-metal Virtual Environment)

If you prefer running the FastAPI app directly on your host machine for development or debugging:

1.  **Configure PostgreSQL with pgvector:**
    Ensure a local PostgreSQL 16 instance is running and the `pgvector` extension is active. Create a database named `youtube_research`.
2.  **Create and Activate Virtual Environment:**
    ```bash
    python -m venv venv
    # Windows:
    .\venv\Scripts\activate
    # macOS/Linux:
    source venv/bin/activate
    ```
3.  **Install Dependencies:**
    ```bash
    pip install -r requirements.txt
    ```
4.  **Export Local Database Connection:**
    Update `DATABASE_URL` in `.env`:
    ```env
    DATABASE_URL=postgresql+asyncpg://<username>:<password>@localhost:5432/youtube_research
    ```
5.  **Execute Database Migrations:**
    ```bash
    alembic -x env=dev upgrade head
    ```
6.  **Start Development Server:**
    Launch the FastAPI app with Uvicorn (hot-reload enabled):
    ```bash
    uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
    ```
    The Swagger API documentation will be available at `http://127.0.0.1:8000/docs`.

---

## Feedback Ticketing & Object Storage (`Supabase S3 + GitHub Issues`)

ResearchTube includes an integrated bug reporting and support ticketing subsystem:

*   **Generic Object Storage (`app/storage/supabase_storage.py`):** Reusable S3-compatible client (`SupabaseStorageService`) supporting `upload_bytes`, `delete_object`, `get_presigned_url`, and filename sanitization.
*   **Modular Feedback Services (`app/services/feedback/`):** Split into `constants.py` (dropdown options & label maps), `attachment_service.py` (MIME/size validation & Supabase S3 upload), `github_sync_service.py` (two-way webhook + concurrent pull-sync + timeout issue recovery), and `feedback_service.py` (ticket CRUD, follow-up comments, user self-close, reopen, and S3 cleanup on delete).
*   **Feedback Routes (`app/routes/feedback/`):** Divided into `options_routes.py`, `ticket_routes.py`, `ticket_actions_routes.py`, and `webhook_routes.py`.
*   **Setup Instructions:** Follow **Section 10** of [ENV_SETUP.md](ENV_SETUP.md#10-feedback-ticketing--bug-reporting-supabase-s3--github-issues) to configure `SUPABASE_S3_*` and `GITHUB_FEEDBACK_*` variables.

---

## Testing

The backend includes a comprehensive unit test suite in `backend/tests/` covering `agents`, `core`, `db`, `external_service`, `graph`, `llm`, `prompts`, `rag`, `routes`, `sandbox`, `services`, `storage`, `tools`, and `utils`.

For full testing rules, component patterns, and conventions, see **[TESTING.md](TESTING.md)**.

*   **Run inside Docker (Recommended):**
    ```bash
    docker compose exec -T api pytest -W error::RuntimeWarning
    ```
*   **Run locally (from `backend/` with venv active):**
    ```bash
    pytest -W error::RuntimeWarning
    ```
