# ResearchTube - Backend Environment Setup

Comprehensive reference guide to obtaining third-party API credentials, configuring local and production environment variables in `.env`, executing database migrations, and running the backend service.

### Related Documentation Links
* [Backend Architecture & API Documentation (README.md)](README.md) - Architectural design, database schemas, LangGraph multi-agent DAG, conversational RAG chat engine, and API routes.
* [Database Migrations Guide (MIGRATIONS.md)](MIGRATIONS.md) - Operational instructions for Alembic migrations, dual workmode execution (`-x env=dev` and `-x env=prod`), and Supabase connection poolers.

---

## Table of Contents

- [Quick Start](#quick-start)
- [Environment Variables Reference](#environment-variables-reference)
- [Obtaining Required & Optional Credentials](#obtaining-required--optional-credentials)
  - [1. Google Gemini API Key (Required)](#1-google-gemini-api-key-required)
  - [2. YouTube Data API v3 Key (Required)](#2-youtube-data-api-v3-key-required)
  - [3. Google OAuth 2.0 Credentials (Required)](#3-google-oauth-20-credentials-required)
  - [4. Database Connection Strings (Required)](#4-database-connection-strings-required)
  - [5. JWT Secret Key (Required)](#5-jwt-secret-key-required)
  - [6. Email / SMTP Credentials (Forgot Password)](#6-email--smtp-credentials-forgot-password)
  - [7. OpenAI API Key (Recommended Primary LLM & Embeddings)](#7-openai-api-key-recommended-primary-llm--embeddings)
  - [8. E2B Sandbox & Firecrawl API Keys (Optional Tools)](#8-e2b-sandbox--firecrawl-api-keys-optional-tools)
  - [9. Proxy Configuration (Production Only)](#9-proxy-configuration-production-only)
  - [10. Feedback Ticketing & Bug Reporting (Supabase S3 + GitHub Issues)](#10-feedback-ticketing--bug-reporting-supabase-s3--github-issues)
- [Optional LangSmith Observability](#optional-langsmith-observability)
- [Running Locally with Docker](#running-locally-with-docker)
- [Production Deployment (Vercel Backend)](#production-deployment-vercel-backend)
- [.env.example Configuration Template](#envexample-configuration-template)

---

## Quick Start

```bash
# 1. Copy the configuration template
cp .env.example .env

# 2. Populate your credentials in .env (see step-by-step guides below)
# 3. Start the application stack with Docker Compose
docker compose up --build -d

# 4. Verify database schema and run migrations
docker compose exec api alembic -x env=dev upgrade head
```

* API Server: **http://localhost:8000**
* Interactive Swagger Docs: **http://localhost:8000/docs**
* Health Status Endpoint: **http://localhost:8000/health**

---

## Environment Variables Reference

| Variable | Requirement | Default | Description |
|---|---|---|---|
| `GEMINI_API_KEY` | **Required** | None | Google AI Studio API key for Gemini models & fallback embeddings |
| `YOUTUBE_API_KEY` | **Required** | None | YouTube Data API v3 key for search queries and video metadata |
| `DATABASE_URL` | **Required** | None | Local Docker PostgreSQL connection string (`postgresql+asyncpg://...`) |
| `ENVIRONMENT` | **Required** | `dev` | Operational mode: `dev` (local Docker) or `prod` (cloud / Supabase) |
| `JWT_SECRET_KEY` | **Required** | None | 256-bit cryptographically secure hex secret for JWT signing |
| `GOOGLE_CLIENT_ID` | **Required** | None | Google Cloud OAuth 2.0 Web Client ID for social authentication |
| `GOOGLE_CLIENT_SECRET` | **Required** | None | Google Cloud OAuth 2.0 Client Secret |
| `PROD_DATABASE_URL` | **Prod only** | None | Remote PostgreSQL pooler URL (Supabase port `6543` or `5432`) |
| `FRONTEND_URL_PROD` | **Prod only** | None | Deployed frontend origin used for CORS & OAuth callbacks |
| `FRONTEND_URL_DEV` | Optional | `http://localhost:5173` | Local development frontend origin |
| `OPENAI_API_KEY` | Recommended | None | OpenAI API key for primary LLM & embeddings (falls back to Gemini) |
| `OPENAI_MODEL` | Optional | `gpt-5.4-mini` | Primary OpenAI chat/reasoning model |
| `GEMINI_MODEL` | Optional | `gemini-3.5-flash` | Google Gemini chat/reasoning model |
| `EMBEDDING_PROVIDER` | Optional | `openai` | Embedding provider preference (`openai` or `gemini`) |
| `OPENAI_EMBEDDING_MODEL` | Optional | `text-embedding-3-small` | OpenAI embedding model name |
| `EMBEDDING_MODEL` | Optional | `gemini-embedding-001` | Google Gemini embedding model name |
| `EMBEDDING_DIMENSION` | Optional | `768` | Dense vector dimension stored in PostgreSQL `pgvector` |
| `LANGSMITH_TRACING` | Optional | `false` | Explicit opt-in; when false the app creates no LangSmith client/callbacks and makes no LangSmith requests |
| `LANGSMITH_API_KEY` | Required when tracing | None | Tracing-only key (recommended for ingestion) or workspace service key; always store as a secret |
| `LANGSMITH_PROJECT` | Optional | `researchtube-local` | Trace project name; use a distinct value for local, staging, and production |
| `LANGSMITH_AGENT_ID` | Optional | None | Reserved for future agent-address integration; not required by the current project-based tracer |
| `LANGSMITH_AGENT_ENVIRONMENT` | Optional | `local` | Trace environment (`local`, `staging`, or `production`) |
| `LANGSMITH_WORKSPACE_ID` | Conditional | None | Required when an API key can access multiple workspaces |
| `LANGSMITH_ENDPOINT` | Optional | `https://api.smith.langchain.com` | API endpoint for the same region as the LangSmith workspace (`api`, `eu.api`, or `apac.api`) |
| `LANGSMITH_TRACING_SAMPLING_RATE` | Optional | `1.0` | Fraction of traces exported; production policy is 100% |
| `JWT_ALGORITHM` | Optional | `HS256` | Token signature cryptographic algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Optional | `1440` | JWT Access Token expiration duration in minutes (24 hours) |
| `REFRESH_TOKEN_EXPIRE_DAYS` | Optional | `7` | Sliding Refresh Token expiration window in days |
| `REFRESH_TOKEN_ROTATION_GRACE_PERIOD_SEC` | Optional | `30` | Multi-tab concurrency grace window for rotated refresh tokens |
| `EMAIL_PROVIDER` | Optional | `smtp` | Email delivery backend (`smtp`) |
| `EMAIL_FROM` | Optional | `ResearchTubeAI <...>` | Sender display name and address for password reset emails |
| `PASSWORD_RESET_TOKEN_EXPIRE_MINUTES` | Optional | `15` | Password reset link validity in minutes |
| `SMTP_HOST` | Optional | `smtp.gmail.com` | Outbound SMTP relay hostname |
| `SMTP_PORT` | Optional | `587` | Outbound SMTP port (`587` for STARTTLS) |
| `SMTP_USER` | Optional | None | SMTP login username (e.g., your Gmail address) |
| `SMTP_PASSWORD` | Optional | None | SMTP password or 16-char Gmail App Password |
| `SMTP_USE_TLS` | Optional | `true` | Enable STARTTLS encryption for SMTP |
| `E2B_API_KEY` | Optional | None | E2B cloud micro-VM sandbox key for Python & C++ execution |
| `PYTHON_SANDBOX_TIMEOUT_SEC` | Optional | `60` | Max execution timeout for Python sandbox runs |
| `CPP_SANDBOX_TIMEOUT_SEC` | Optional | `60` | Max execution timeout for C++ sandbox runs |
| `CPP_DEFAULT_COMPILER_FLAGS` | Optional | `-std=c++20 -O2 -Wall -Wextra` | Default `g++` compiler flags in C++ sandbox |
| `FIRECRAWL_API_KEY` | Optional | None | Firecrawl API key for deep web page scraping |
| `FIRECRAWL_BASE_URL` | Optional | `https://api.firecrawl.dev/v1` | Firecrawl API base endpoint |
| `YOUTUBE_PROXY_URL` | Prod only | None | Generic or ScraperAPI proxy URL to prevent cloud IP bans |
| `WEBSHARE_PROXY_USERNAME` | Optional | None | Webshare rotating residential proxy username |
| `WEBSHARE_PROXY_PASSWORD` | Optional | None | Webshare rotating residential proxy password |
| `SUPABASE_S3_ENDPOINT` | Feedback S3 | None | Supabase Storage S3 endpoint (`https://<project-ref>.storage.supabase.co/storage/v1/s3`) |
| `SUPABASE_S3_REGION` | Optional | `ap-northeast-1` | Supabase Storage S3 region |
| `SUPABASE_S3_ACCESS_KEY_ID` | Feedback S3 | None | Supabase Storage S3 Access Key ID |
| `SUPABASE_S3_SECRET_ACCESS_KEY` | Feedback S3 | None | Supabase Storage S3 Secret Access Key |
| `SUPABASE_FEEDBACK_BUCKET` | Optional | `feedback-attachments` | Supabase Storage bucket name for ticket screenshots |
| `SUPABASE_PUBLIC_STORAGE_BASE_URL` | Optional | None | Public object base URL for inline screenshot links |
| `GITHUB_FEEDBACK_REPO` | Feedback GitHub | None | Private GitHub repository for feedback issues (e.g. `username/ResearchTube-Feedback`) |
| `GITHUB_FEEDBACK_TOKEN` | Feedback GitHub | None | Fine-grained PAT (`Issues: Read and write`) for the feedback repo |
| `GITHUB_FEEDBACK_WEBHOOK_SECRET` | Feedback GitHub | None | HMAC SHA-256 secret for `POST /feedback/webhooks/github` |

---

## Obtaining Required & Optional Credentials

### 1. Google Gemini API Key (Required)

Used for: Multi-agent LLM reasoning (fallback/primary) and Gemini 768-dim text embeddings.

**Steps:**
1. Open Google AI Studio: [https://aistudio.google.com/app/apikey](https://aistudio.google.com/app/apikey)
2. Click **"Create API key"**.
3. Select an existing Google Cloud project or create a new one.
4. Copy the generated key (starts with `AIza`).

```env
GEMINI_API_KEY=AIza...your_key_here
```

> Note: Do not use OAuth access tokens starting with `AQ.` as they expire quickly.

---

### 2. YouTube Data API v3 Key (Required)

Used for: Searching YouTube for video tutorials and fetching views, likes, comments, and channel metadata.

**Steps:**
1. Open Google Cloud Console: [https://console.cloud.google.com](https://console.cloud.google.com)
2. Select or create your project.
3. Go to **APIs & Services -> Library**, search **"YouTube Data API v3"**, and click **Enable**.
4. Go to **APIs & Services -> Credentials** -> **"+ Create Credentials" -> "API Key"**.
5. *(Recommended)* Click **"Restrict Key"** and restrict it to **YouTube Data API v3**.

```env
YOUTUBE_API_KEY=AIza...your_key_here
```

> Default quota: 10,000 units/day (search = 100 units, video details = 1 unit).

---

### 3. Google OAuth 2.0 Credentials (Required)

Used for: "Continue with Google" OAuth 2.0 authentication.

**Steps:**
1. Open [https://console.cloud.google.com/apis/credentials](https://console.cloud.google.com/apis/credentials).
2. If not configured yet, go to **OAuth Consent Screen**:
   - User Type: **External**, App Name: **ResearchTube**, and add your email under **Test users**.
3. Return to **Credentials** -> **"+ Create Credentials" -> "OAuth 2.0 Client ID"**:
   - Application Type: **Web application**
   - Name: **ResearchTube Backend**
4. Add **Authorized Redirect URIs**:
   ```text
   http://localhost:8000/auth/google/callback
   https://your-backend-domain.com/auth/google/callback
   ```
5. Click **Create** and copy the **Client ID** and **Client Secret**.

```env
GOOGLE_CLIENT_ID=197336418001-xxxx.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=GOCSPX-xxxx
```

---

### 4. Database Connection Strings (Required)

ResearchTube uses PostgreSQL 16 with `pgvector` for 768-dim embeddings and `tsvector` full-text search. See [MIGRATIONS.md](MIGRATIONS.md) for migration commands.

#### Local Development (Docker PostgreSQL)
```env
ENVIRONMENT=dev
DATABASE_URL=postgresql+asyncpg://postgres:postgres@postgres:5432/youtube_research
```
*(If running FastAPI directly on your host machine outside Docker, replace `@postgres:` with `@localhost:`.)*

#### Production Database (Supabase)
1. Create a project at [https://supabase.com](https://supabase.com) and set a strong database password.
2. In **Database -> Extensions**, enable `vector` (`pgvector`).
3. Click **Connect** (top bar) -> select **Transaction pooler** (port `6543`) or **Session pooler** (port `5432`) and copy the URI:
   ```env
   ENVIRONMENT=prod
   PROD_DATABASE_URL=postgresql://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:6543/postgres
   ```
   > Important: Always copy the exact pooler shard (`aws-0-...` vs `aws-1-...`) from Supabase **Connect**, and URL-encode special characters in passwords (e.g., `@` → `%40`).

---

### 5. JWT Secret Key (Required)

Used for: Signing and verifying JWT access tokens.

**Steps:**
Run either command in your terminal to generate a 256-bit hex secret:
```bash
python -c "import secrets; print(secrets.token_hex(32))"
# or
openssl rand -hex 32
```

```env
JWT_SECRET_KEY=replace_with_your_64_character_hex_secret
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=1440
REFRESH_TOKEN_EXPIRE_DAYS=7
REFRESH_TOKEN_ROTATION_GRACE_PERIOD_SEC=30
```

---

### 6. Email / SMTP Credentials (Forgot Password)

Used for: Sending password reset link emails (`/auth/forgot-password`).

**Steps (Using Gmail SMTP):**
1. Enable **2-Step Verification** on your Google Account ([https://myaccount.google.com/security](https://myaccount.google.com/security)).
2. Visit **App Passwords** ([https://myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords)).
3. Create a new App Password named **ResearchTube** and copy the 16-character password (remove spaces).
4. Set `SMTP_USER` to your Gmail address and `SMTP_PASSWORD` to that 16-character App Password.

```env
EMAIL_PROVIDER=smtp
EMAIL_FROM=ResearchTubeAI <you@gmail.com>
PASSWORD_RESET_TOKEN_EXPIRE_MINUTES=15
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=you@gmail.com
SMTP_PASSWORD=your_16_char_app_password
SMTP_USE_TLS=true
```

---

### 7. OpenAI API Key (Recommended Primary LLM & Embeddings)

Used for: Primary `DualLLM` (`gpt-5.4-mini`) and `DualEmbeddingService` (`text-embedding-3-small` at 768 dims). Automatically falls back to Gemini if omitted or rate-limited.

**Steps:**
1. Sign in at [https://platform.openai.com/api-keys](https://platform.openai.com/api-keys).
2. Click **"Create new secret key"**, name it **ResearchTube**, and copy the `sk-proj-...` key.

```env
OPENAI_API_KEY=sk-proj-...
OPENAI_MODEL=gpt-5.4-mini
EMBEDDING_PROVIDER=openai
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
```

---

### 8. E2B Sandbox & Firecrawl API Keys (Optional Tools)

- **E2B Cloud Micro-VM (`E2B_API_KEY`):** Powers isolated Python (charts, PDF/CSV artifacts) and C++ execution in chat & `/sandbox/*`.
  1. Sign up at [https://e2b.dev](https://e2b.dev) and open the **Dashboard → API Keys**.
  2. Create and copy your `e2b_...` key.
- **Firecrawl (`FIRECRAWL_API_KEY`):** Powers deep web page scraping when Live Web Search is enabled in chat.
  1. Sign up at [https://www.firecrawl.dev](https://www.firecrawl.dev) and open **API Keys**.
  2. Copy your `fc-...` key.

```env
E2B_API_KEY=e2b_...
PYTHON_SANDBOX_TIMEOUT_SEC=60
CPP_SANDBOX_TIMEOUT_SEC=60
CPP_DEFAULT_COMPILER_FLAGS=-std=c++20 -O2 -Wall -Wextra

FIRECRAWL_API_KEY=fc-...
FIRECRAWL_BASE_URL=https://api.firecrawl.dev/v1
```

---

### 9. Proxy Configuration (Production Only)

YouTube blocks transcript requests from cloud datacenter IPs (Cloud Run, AWS, Render). Configure one of:
- **Option A — Webshare Rotating Residential (Recommended):** Register at [https://proxy.webshare.io](https://proxy.webshare.io), go to **Proxy → Residential**, and copy your username/password.
- **Option B — Generic HTTP Proxy / ScraperAPI:** Set `YOUTUBE_PROXY_URL`.

```env
WEBSHARE_PROXY_USERNAME=your_residential_username
WEBSHARE_PROXY_PASSWORD=your_residential_password
# or
YOUTUBE_PROXY_URL=http://scraperapi:YOUR_API_KEY@proxy-server.scraperapi.com:8001
```

---

## Optional LangSmith Observability

LangSmith is an additional observability feature, not an application dependency.
Research, chat, RAG, agents, embeddings, authentication, and database operations
continue normally when tracing is disabled or when LangSmith is unavailable.

### Disable tracing (default and safest fallback)

Tracing requires both an explicit opt-in and a non-empty key. This configuration
works in local, CI, staging, and production:

```env
LANGSMITH_TRACING=false
LANGSMITH_API_KEY=
```

When disabled, the backend performs no LangSmith import, creates no LangSmith
client or callbacks, and sends no LangSmith network requests. You may omit every
other `LANGSMITH_*` variable. If tracing is enabled but its client, callback,
span, export, or flush operation fails, the AI workflow continues and only a
structured warning is logged.

### Create the appropriate API key

In the LangSmith workspace, open **Settings → API Keys → API Key**:

- Use a **Tracing Only** key for normal backend trace ingestion. It is write-only
  and has the smallest useful permission scope.
- Use a workspace **Service Key** only when backend automation must also call
  management, query, evaluation, or feedback APIs.
- Do not deploy a personal access token to production.

Copy the key when it is created; LangSmith does not display it again. Store it in
`.env` only for local development and in Vercel's encrypted environment settings
for production. Never commit it.

### Choose the matching region

The UI hostname, API endpoint, API key, and workspace must belong to the same
region. Traces do not move between regional organizations.

| Workspace UI | `LANGSMITH_ENDPOINT` |
|---|---|
| `https://smith.langchain.com` | `https://api.smith.langchain.com` |
| `https://eu.smith.langchain.com` | `https://eu.api.smith.langchain.com` |
| `https://apac.smith.langchain.com` | `https://apac.api.smith.langchain.com` |

This project currently uses the APAC workspace, so local and production should
normally use `https://apac.api.smith.langchain.com`.

### Enable tracing locally

Add this to `backend/.env`:

```env
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=lsv2_your_tracing_only_key
LANGSMITH_PROJECT=researchtube-local
LANGSMITH_AGENT_ID=
LANGSMITH_AGENT_ENVIRONMENT=local
LANGSMITH_WORKSPACE_ID=
LANGSMITH_ENDPOINT=https://apac.api.smith.langchain.com
LANGSMITH_TRACING_SAMPLING_RATE=1.0
```

`LANGSMITH_WORKSPACE_ID` is normally unnecessary for a tracing-only key tied to
one workspace. Set it only when an organization-scoped key requires an explicit
workspace. `LANGSMITH_AGENT_ID` is not used by the current project-based tracing
implementation and may remain empty.

Docker reads `env_file` values when it creates the API container. A simple
`docker compose restart api` does **not** reload changed environment variables.
Recreate the API container after every `.env` change:

```bash
cd backend
docker compose up -d --force-recreate api
docker compose logs --since=2m api
```

Verify the effective configuration without printing the secret:

```bash
docker compose exec -T api python -c "from app.core.config import settings; print({'enabled': settings.LANGSMITH_TRACING, 'has_key': bool(settings.LANGSMITH_API_KEY), 'project': settings.LANGSMITH_PROJECT, 'environment': settings.LANGSMITH_AGENT_ENVIRONMENT, 'endpoint': settings.LANGSMITH_ENDPOINT})"
```

Generate a **new** research run or chat response. Historical executions cannot be
backfilled as traces. Open the APAC LangSmith UI, select `researchtube-local`,
then select **Tracing → Traces** and open the root run.

### Enable tracing on Vercel production

Open the backend Vercel project and go to **Settings → Environment Variables**.
Add the following values to the **Production** environment:

```env
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=lsv2_your_production_tracing_key
LANGSMITH_PROJECT=researchtube-production
LANGSMITH_AGENT_ENVIRONMENT=production
LANGSMITH_ENDPOINT=https://apac.api.smith.langchain.com
LANGSMITH_TRACING_SAMPLING_RATE=1.0
```

Mark `LANGSMITH_API_KEY` as sensitive. The backend Vercel CD workflow runs
`vercel pull --environment=production`, so LangSmith variables belong in Vercel
and do not need to be duplicated in GitHub Actions secrets.

Vercel environment changes apply only to new deployments. After adding, changing,
rotating, or disabling LangSmith variables, redeploy the backend from Vercel or
push a backend commit that triggers `backend-vercel-cd.yml`. Merely refreshing
the browser does not reload server environment variables.

To disable production tracing later, change:

```env
LANGSMITH_TRACING=false
```

Then redeploy. The application will continue without LangSmith even if the key is
still present, although removing unused secrets is recommended.

### What is traced

- `youtube_research.pipeline`: full seven-node YouTube LangGraph execution.
- `chat.turn` and `chat.turn.stream`: non-streaming and streaming chat turns.
- LLM provider attempts, model/fallback metadata, latency, tokens, and costs.
- Transcript ingestion, embedding providers, query embeddings, BM25, pgvector
  dense search, hybrid RRF results, web search, and sandbox operations.
- Root metadata including `user_id`, optional `username`, `session_id`,
  `research_run_id`, pipeline, scope, and environment.

Trace payloads redact credentials, bearer/JWT tokens, email addresses, database
and proxy URLs, full embedding vectors, and base64 data. RAG transcript text and
embedding values use bounded previews rather than unbounded payloads.

### Useful LangSmith filters

Stay on the **Traces** tab to measure complete root workflows. Use **Runs** only
when inspecting individual graph nodes or child spans.

```text
metadata.user_id:"DATABASE-USER-UUID"
metadata.username:"langsmith_test"
metadata.pipeline:"youtube_research"
metadata.pipeline:"chat"
metadata.environment:"production"
```

Combine these with the UI's `error` status filter. Prefer `user_id` because it is
stable; usernames can change, and email-shaped values are redacted.

### Key rotation and refresh procedure

1. Create a new tracing-only key in the same regional workspace.
2. Replace `LANGSMITH_API_KEY` in local `.env` or Vercel Production variables.
3. Recreate the Docker API container or redeploy Vercel.
4. Generate one new test trace and verify it in the expected project.
5. Revoke the previous key only after the new trace arrives successfully.

### Troubleshooting

- `403 Forbidden`: the key, endpoint, organization, or workspace does not match.
  Confirm APAC uses `https://apac.api.smith.langchain.com` and view traces at
  `https://apac.smith.langchain.com`.
- No project is visible: projects appear after their first successfully ingested
  trace. Generate a new AI request and wait briefly.
- No user-filtered traces: open a root trace and confirm `Attributes → Metadata`
  contains `user_id`; expand the time range and use the real database UUID.
- Old environment values: recreate Docker with `--force-recreate` or redeploy
  Vercel. Restarting or browser refresh alone is insufficient.
- Multipart-ingest warnings: check endpoint/key configuration. These warnings are
  fail-open and do not invalidate the AI response.

For the full trace hierarchy, privacy policy, and validation matrix, see
**[LangSmith Observability](langsmith_obseravlity.md)**.

---

## Running Locally with Docker

```bash
# 1. Build and launch services in background
docker compose up --build -d

# 2. Apply database migrations
docker compose exec api alembic -x env=dev upgrade head

# 3. View real-time container logs
docker compose logs -f api

# 4. Stop containers
docker compose down
```

---

## Production Deployment (Vercel Backend)

Set these variables in the backend Vercel project under **Settings → Environment
Variables → Production**, and run `alembic -x env=prod upgrade head` before routing
traffic. After changing any variable, redeploy the backend because existing Vercel
deployments do not refresh environment variables in place:

| Variable | Value |
|---|---|
| `ENVIRONMENT` | `prod` |
| `GEMINI_API_KEY` | Your Google AI Studio key |
| `YOUTUBE_API_KEY` | Your Google Cloud YouTube Data API key |
| `GOOGLE_CLIENT_ID` | Your OAuth 2.0 Web Client ID |
| `GOOGLE_CLIENT_SECRET` | Your OAuth 2.0 Client Secret |
| `PROD_DATABASE_URL` | Your Supabase pooler URL (port `6543` or `5432`) |
| `JWT_SECRET_KEY` | Your 64-character random hex key |
| `FRONTEND_URL_PROD` | Your production frontend URL (e.g. `https://researchtube.vercel.app`) |
| `YOUTUBE_PROXY_URL` / `WEBSHARE_PROXY_*` | Your residential or ScraperAPI proxy credentials |
| `LANGSMITH_TRACING` | Optional: `true` to opt in, otherwise `false` |
| `LANGSMITH_API_KEY` | Optional sensitive tracing-only key |
| `LANGSMITH_PROJECT` | `researchtube-production` when enabled |
| `LANGSMITH_AGENT_ENVIRONMENT` | `production` when enabled |
| `LANGSMITH_ENDPOINT` | `https://apac.api.smith.langchain.com` for this APAC workspace |
| `LANGSMITH_TRACING_SAMPLING_RATE` | `1.0` for complete tracing |

---

### 10. Feedback Ticketing & Bug Reporting (Supabase S3 + GitHub Issues)

Used for: The in-app **Report a Bug** modal, **My Tickets** (`/feedback`) dashboard, screenshot/log uploads, two-way GitHub Issues synchronization, and automatic S3 attachment cleanup on ticket deletion.

#### Step A: Supabase S3 Storage Credentials (`feedback-attachments`)
1. Open your project in [Supabase Dashboard](https://supabase.com/dashboard) → **Storage** → **New bucket**:
   - Name: `feedback-attachments`
   - Enable **Public bucket** (so GitHub Issues and the ticket UI can render image previews via `SUPABASE_PUBLIC_STORAGE_BASE_URL`; leave disabled if you prefer 7-day presigned URLs).
2. Go to **Project Settings → Storage → S3 Access Keys**:
   - Click **New access key**, give it a name (e.g. `researchtube-feedback`), and copy:
     - **Access key ID** → `SUPABASE_S3_ACCESS_KEY_ID`
     - **Secret access key** → `SUPABASE_S3_SECRET_ACCESS_KEY`
3. Copy the **S3 Connection Endpoint** and **Region** shown on the same page:
   - `SUPABASE_S3_ENDPOINT=https://<project-ref>.storage.supabase.co/storage/v1/s3`
   - `SUPABASE_S3_REGION=ap-northeast-1` *(match your Supabase project region)*
4. Set the public base URL (if your bucket is public):
   - `SUPABASE_PUBLIC_STORAGE_BASE_URL=https://<project-ref>.supabase.co/storage/v1/object/public/feedback-attachments`

```env
SUPABASE_S3_ENDPOINT=https://your-project-ref.storage.supabase.co/storage/v1/s3
SUPABASE_S3_REGION=ap-northeast-1
SUPABASE_S3_ACCESS_KEY_ID=your_supabase_s3_access_key_id
SUPABASE_S3_SECRET_ACCESS_KEY=your_supabase_s3_secret_access_key
SUPABASE_FEEDBACK_BUCKET=feedback-attachments
SUPABASE_PUBLIC_STORAGE_BASE_URL=https://your-project-ref.supabase.co/storage/v1/object/public/feedback-attachments
```

#### Step B: GitHub Feedback Repository, Status Labels & Token
1. Create a dedicated GitHub repository (e.g. `your-username/ResearchTube-Feedback`) and set:
   ```env
   GITHUB_FEEDBACK_REPO=your-username/ResearchTube-Feedback
   ```
2. Create these `status:*` labels in **Issues → Labels** so status updates sync cleanly to **My Tickets**:
   - `status:open` (`#980131`) — New ticket awaiting triage
   - `status:in_progress` (`#0e8a16`) — Team is actively working on it
   - `status:waiting_on_user` (`#5319e7`) — Waiting for user reply/logs
   - `status:resolved` (`#0075ca`) — Fix verified
   - `status:closed` (`#6e7781`) — Closed
   *(Optional: create a GitHub Project Kanban board linked to the repository and update the `status:*` label in the card's side panel when moving columns.)*
3. Generate a **Personal Access Token** at **GitHub → Settings → Developer settings → Personal access tokens → Fine-grained tokens**:
   - **Repository access:** Only select repositories → `ResearchTube-Feedback`
   - **Permissions:** **Issues** → `Read and write`
   - Copy the token into `GITHUB_FEEDBACK_TOKEN=github_pat_...`

#### Step C: GitHub Webhook (Production Real-Time Sync)
1. Generate a 64-character hex secret:
   ```bash
   python -c "import secrets; print(secrets.token_hex(32))"
   ```
   Paste it into `GITHUB_FEEDBACK_WEBHOOK_SECRET=`.
2. In your GitHub feedback repo, go to **Settings → Webhooks → Add webhook**:
   - **Payload URL:** `https://<your-backend-domain>/feedback/webhooks/github`
   - **Content type:** `application/json`
   - **Secret:** Same secret as `GITHUB_FEEDBACK_WEBHOOK_SECRET`
   - **Events:** Let me select individual events → check **Issues** and **Issue comments**
   - Click **Add webhook**.
   > **Local Development Note:** GitHub cannot reach `http://localhost:8000` without a tunnel (such as `ngrok`). Even without a webhook locally, ResearchTube automatically runs **concurrent GitHub REST API pull-sync** whenever you load or click **Refresh** in **My Tickets**.

---

## `.env.example` Configuration Template

This matches [`backend/.env.example`](.env.example) with all compulsory fields and safe defaults pre-filled:

```env
# ============================================================
# 1. REQUIRED API KEYS
# ============================================================
GEMINI_API_KEY=AIzaSy_your_gemini_api_key_here
YOUTUBE_API_KEY=AIzaSy_your_youtube_data_api_v3_key_here

# Optional (Recommended): Primary LLM & embeddings provider (falls back to Gemini if omitted)
OPENAI_API_KEY=sk-proj-your_openai_api_key_here

# ============================================================
# 2. RUNTIME ENVIRONMENT & DATABASE
# ============================================================
# Use 'dev' for local Docker PostgreSQL, or 'prod' for Supabase / hosted PostgreSQL
ENVIRONMENT=dev

# Local Docker PostgreSQL (compulsory for dev)
DATABASE_URL=postgresql+asyncpg://postgres:postgres@postgres:5432/youtube_research

# Production Hosted PostgreSQL / Supabase Pooler (required when ENVIRONMENT=prod)
# PROD_DATABASE_URL=postgresql://postgres.<project_ref>:<password>@aws-0-<region>.pooler.supabase.com:6543/postgres
PROD_DATABASE_URL=

# ============================================================
# 3. LLM & EMBEDDING MODELS (Pre-filled Defaults)
# ============================================================
OPENAI_MODEL=gpt-5.4-mini
GEMINI_MODEL=gemini-3.5-flash
EMBEDDING_PROVIDER=openai
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
EMBEDDING_MODEL=gemini-embedding-001
EMBEDDING_DIMENSION=768

# ============================================================
# 4. LANGSMITH OBSERVABILITY
# ============================================================
LANGSMITH_TRACING=false
LANGSMITH_API_KEY=
LANGSMITH_PROJECT=researchtube-local
LANGSMITH_AGENT_ID=
LANGSMITH_AGENT_ENVIRONMENT=local
LANGSMITH_WORKSPACE_ID=
LANGSMITH_ENDPOINT=https://apac.api.smith.langchain.com
LANGSMITH_TRACING_SAMPLING_RATE=1.0

# ============================================================
# 5. JWT AUTHENTICATION (Compulsory)
# ============================================================
# Generate with: python -c "import secrets; print(secrets.token_hex(32))"
JWT_SECRET_KEY=replace_with_a_random_64_character_hex_secret
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=1440
REFRESH_TOKEN_EXPIRE_DAYS=7
REFRESH_TOKEN_ROTATION_GRACE_PERIOD_SEC=30

# ============================================================
# 5. GOOGLE OAUTH 2.0 & FRONTEND URLs
# ============================================================
GOOGLE_CLIENT_ID=your_google_client_id.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=GOCSPX-your_google_client_secret
FRONTEND_URL_DEV=http://localhost:5173
# Required when ENVIRONMENT=prod
FRONTEND_URL_PROD=

# ============================================================
# 6. EMAIL / SMTP (Forgot & Reset Password)
# ============================================================
EMAIL_PROVIDER=smtp
EMAIL_FROM=ResearchTubeAI <you@gmail.com>
PASSWORD_RESET_TOKEN_EXPIRE_MINUTES=15
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=you@gmail.com
SMTP_PASSWORD=your_16_char_gmail_app_password
SMTP_USE_TLS=true

# ============================================================
# 7. OPTIONAL EXTERNAL SERVICES (Sandbox & Web Scraping)
# ============================================================
# E2B Cloud Micro-VM Sandbox (Python & C++ execution)
E2B_API_KEY=e2b_your_api_key_here
PYTHON_SANDBOX_TIMEOUT_SEC=60
CPP_SANDBOX_TIMEOUT_SEC=60
CPP_DEFAULT_COMPILER_FLAGS=-std=c++20 -O2 -Wall -Wextra

# Firecrawl (Deep web page scraping)
FIRECRAWL_API_KEY=fc-your_api_key_here
FIRECRAWL_BASE_URL=https://api.firecrawl.dev/v1

# ============================================================
# 8. YOUTUBE TRANSCRIPT PROXIES (Production Only)
# ============================================================
# Option A: Webshare Rotating Residential Proxy (Recommended)
WEBSHARE_PROXY_USERNAME=
WEBSHARE_PROXY_PASSWORD=

# Option B: Generic HTTP/HTTPS Proxy or ScraperAPI
YOUTUBE_PROXY_URL=

# ============================================================
# 9. FEEDBACK TICKETING (Supabase S3 + GitHub Issues)
# ============================================================
SUPABASE_S3_ENDPOINT=https://your-project-ref.storage.supabase.co/storage/v1/s3
SUPABASE_S3_REGION=ap-northeast-1
SUPABASE_S3_ACCESS_KEY_ID=
SUPABASE_S3_SECRET_ACCESS_KEY=
SUPABASE_FEEDBACK_BUCKET=feedback-attachments
SUPABASE_PUBLIC_STORAGE_BASE_URL=https://your-project-ref.supabase.co/storage/v1/object/public/feedback-attachments

GITHUB_FEEDBACK_REPO=your-username/ResearchTube-Feedback
GITHUB_FEEDBACK_TOKEN=
GITHUB_FEEDBACK_WEBHOOK_SECRET=
```
