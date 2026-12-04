# GitHub Actions CI/CD & Automation Workflows

This directory contains all CI, CD, database migration, and production monitoring workflows for **ResearchTube**.

---

## 1. Workflow Inventory

| Workflow | File | Triggers | Purpose |
|---|---|---|---|
| **Backend CI** | [`workflows/backend-ci.yml`](workflows/backend-ci.yml) | `push` / `pull_request` (`main`, `backend/**`), `workflow_dispatch` | Parallel Python `venv` + Docker Compose builds, `localhost:8000` smoke tests, and full `pytest` suite |
| **Backend CD (Vercel)** | [`workflows/backend-vercel-cd.yml`](workflows/backend-vercel-cd.yml) | `push` (`main`, `backend/**`) | Runs Alembic `upgrade head` + FastAPI smoke test, then deploys backend to Vercel Production |
| **Frontend CI** | [`workflows/frontend-ci.yml`](workflows/frontend-ci.yml) | `pull_request` (`main`, `frontend/**`) | Runs `oxlint`, `tsc -b`, `vite build`, `vite preview` smoke test, and production Docker image build |
| **Frontend CD (Vercel)** | [`workflows/frontend-vercel-cd.yml`](workflows/frontend-vercel-cd.yml) | `push` (`main`, `frontend/**`) | Runs lint/typecheck/build/smoke test, then deploys frontend to Vercel Production |
| **Database Migrations (Prod)** | [`workflows/db-migrations-prod.yml`](workflows/db-migrations-prod.yml) | `workflow_dispatch` | Manual Alembic migration preview (`--sql`), `upgrade`, or one-time `stamp head` on Supabase Prod |
| **Prod Health & Keep-Alive** | [`workflows/prod-health-monitor.yml`](workflows/prod-health-monitor.yml) | `schedule` (`12 22 * * *`, `59 9 * * *`, `23 17 * * *`), `workflow_dispatch` | Thrice-daily probe of Vercel frontend, backend API, test login, DB routes, and clean logout |

---

## 2. Detailed Workflow Breakdown

### `backend-ci.yml` — Backend CI
Runs two **parallel** jobs (no `needs:` dependency between them):
- **`venv-build-and-test`**:
  - Spins up a `pgvector/pgvector:pg16` service container on `localhost:5432`.
  - Creates `.venv` on Python `3.11`, installs `backend/requirements.txt`, verifies `app.main:app` imports cleanly, runs `pytest -W error::RuntimeWarning -v`, and smoke-tests `uvicorn app.main:app` on `http://127.0.0.1:8000` (`/health`, `/`, `/openapi.json`).
- **`docker-build-and-test`**:
  - Writes a CI `.env` in `backend/`, runs `docker compose up -d --build` (`api` + `pgvector/pgvector:pg16`), smoke-tests `http://127.0.0.1:8000` (`/health`, `/`, `/openapi.json`), runs `docker compose exec -T api pytest -W error::RuntimeWarning -v`, and tears down with `docker compose down -v`.

### `backend-vercel-cd.yml` — Backend CD (Vercel Production)
- **`build-and-smoke-test`**: Boots `pgvector/pgvector:pg16`, installs `requirements.txt`, runs `alembic -x env=dev upgrade head`, and smoke-tests `uvicorn` on `127.0.0.1:8000`.
- **`deploy-vercel`** (`needs: build-and-smoke-test`): Pulls Vercel production config, builds, and deploys `backend/` to Vercel Production.

### `frontend-ci.yml` & `frontend-vercel-cd.yml` — Frontend CI & CD
- **`frontend-ci.yml`**: Runs `npm ci`, `npx oxlint`, `npx tsc -b`, `npx vite build`, and a `vite preview` smoke test on `127.0.0.1:4173` (`/`, JS bundle asset, `/login`), alongside `docker-build-and-smoke-test` (`docker build --target production`).
- **`frontend-vercel-cd.yml`**: Runs the same pre-deploy checks with `VITE_API_URL_PROD`, then deploys to Vercel Production.

### `db-migrations-prod.yml` — Supabase Production Migrations
Manual-only (`workflow_dispatch`) with three inputs:
- `dry_run` (`boolean`, default `true`): previews SQL via `alembic -x env=prod upgrade ... --sql` without mutating prod.
- `target_revision` (`string`, default `head`): Alembic target revision.
- `stamp_head` (`boolean`, default `false`): one-time `alembic stamp` for pre-existing schemas.

### `prod-health-monitor.yml` — Production Health & Supabase Keep-Alive
Runs thrice daily at `22:12 UTC` (`03:42 AM IST`), `09:59 UTC` (`03:29 PM IST`), and `17:23 UTC` (`10:53 PM IST`):
- Probes frontend (`/`, `/login`, JS bundle).
- Probes backend (`/health`, `/`), logs in with test credentials (`POST /auth/login`), exercises authenticated DB routes (`/auth/me`, `/youtube/history`, `/user/stats`), and revokes the test refresh token (`POST /auth/logout`).

---

## 3. Required GitHub Repository Secrets

| Secret | Used By | Purpose |
|---|---|---|
| `VERCEL_TOKEN` | `backend-vercel-cd.yml`, `frontend-vercel-cd.yml` | Vercel CLI authentication token |
| `VERCEL_ORG_ID` | `backend-vercel-cd.yml`, `frontend-vercel-cd.yml` | Vercel team/organization ID |
| `VERCEL_BACKEND_PROJECT_ID` | `backend-vercel-cd.yml` | Vercel project ID for backend |
| `VERCEL_PROJECT_ID` | `frontend-vercel-cd.yml` | Vercel project ID for frontend |
| `VITE_API_URL_PROD` | `frontend-vercel-cd.yml` | Production backend URL baked into Vite bundle |
| `PROD_DATABASE_URL` | `db-migrations-prod.yml` | Hosted PostgreSQL / Supabase connection URL |
| `FRONTEND_PROD_URL` | `prod-health-monitor.yml` | Deployed frontend URL (optional override) |
| `BACKEND_PROD_URL` | `prod-health-monitor.yml` | Deployed backend URL (optional override) |
| `TEST_USER_EMAIL` / `TEST_USER_PASSWORD` | `prod-health-monitor.yml` | Dedicated test account for authenticated health probes |

---

## 4. What to Edit When Maintaining Workflows

- **Adding new required env vars to `backend/app/core/config.py` (`Settings`):**
  Update the dummy CI env vars in `backend-ci.yml` (`venv` + Docker `.env`), `backend-vercel-cd.yml`, and `db-migrations-prod.yml` so `Settings()` validation succeeds in CI.
- **Upgrading Python or Node versions:**
  Update `python-version` in `backend-*.yml` / `db-migrations-prod.yml` (matching `backend/Dockerfile`) or `node-version` in `frontend-*.yml`.
- **Adding new critical routes or health checks:**
  Extend the smoke-test loops in `backend-ci.yml`, `backend-vercel-cd.yml`, `frontend-ci.yml`, or `prod-health-monitor.yml`.
- **Changing folder structure:**
  Update `paths:` filters and `defaults.run.working-directory` accordingly.

---

## 5. Patterns & Conventions for Future Workflows

Follow these patterns when adding new `.github/workflows/*.yml` files:

1. **Action Versions & Caching:**
   - Use `actions/checkout@v5`, `actions/setup-python@v5` (`cache: "pip"`, `cache-dependency-path: backend/requirements.txt`), and `actions/setup-node@v5` (`cache: "npm"`, `cache-dependency-path: frontend/package-lock.json`).
2. **Path Filtering & Self-Triggering:**
   - Scope `push`/`pull_request` triggers with `paths:` and always include the workflow file itself (e.g. `".github/workflows/my-workflow.yml"`) so workflow edits are tested on PRs.
3. **Concurrency Rules:**
   - Use `cancel-in-progress: true` for CI and scheduled monitors.
   - Use `cancel-in-progress: false` for CD deploys and database migrations so in-flight deployments/migrations are never interrupted mid-run.
4. **Parallelism vs. Gating:**
   - Keep independent checks (`venv` vs. `docker`) as parallel jobs (no `needs:`).
   - Gate deployment jobs with `needs: build-and-smoke-test`.
5. **Service Containers & Clean Teardown:**
   - Use `pgvector/pgvector:pg16` with `pg_isready` healthchecks whenever FastAPI `lifespan` or Alembic runs.
   - Always clean up background servers (`trap "kill $SERVER_PID || true" EXIT`) and Docker Compose stacks (`if: always()` -> `docker compose down -v`).
6. **Step Summaries:**
   - Append concise Markdown status tables to `"$GITHUB_STEP_SUMMARY"` so results are immediately visible in the GitHub Actions UI.
