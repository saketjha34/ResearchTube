# **LangSmith Observability**

ResearchTube exports LangSmith traces for its AI execution paths: YouTube research,
LangGraph agents, transcript ingestion, embeddings, hybrid retrieval, chat, web
search, and sandbox tools. Ordinary authentication, profile, health, and history-read
requests are not traced.

## Identity and trace hierarchy

Every authenticated root trace contains the stable PostgreSQL user UUID in
`user_id` and, when configured, the current human-readable value in `username`.
The UUID remains the canonical identity because usernames can be changed or omitted.
Email and full name are not sent as trace identity metadata.

Research roots are named `youtube_research.pipeline` and include
`research_run_id`. Chat roots are named `chat.turn` or `chat.turn.stream`; the
existing `ChatSession.id` is supplied as `session_id`, which groups all turns in
the same LangSmith thread. Child spans expose graph nodes, provider attempts,
embeddings, dense/BM25/RRF retrieval, web search, and sandbox operations.

Useful filters include:

```text
metadata.username:"langsmith_test"
metadata.username:"saket"
user_id:<database-user-uuid>
```

Combine a username filter with LangSmith's Error status filter to investigate one
user's failures. Successful traces are retained for comparison, latency/cost
analysis, fallback monitoring, and cases where a technically successful answer was
low quality.

## Configuration

Local tracing is disabled by default. Configure `backend/.env`:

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

Use distinct projects/environments for local, staging, and production. Production
uses a sampling rate of `1.0`, so every AI workflow is traced. Store the API key as
a sensitive variable in the backend Vercel project. Docker Compose already forwards
local `.env` values into the API container.

After changing local values, recreate the API with
`docker compose up -d --force-recreate api`; a restart does not reload `env_file`.
After changing Vercel values, create a new deployment; an existing deployment and
a browser refresh do not receive updated server environment variables.

The application initializes LangSmith imports and the client lazily only after an
explicit opt-in. Missing credentials or `LANGSMITH_TRACING=false` produces a no-op
path with no client, callback, or LangSmith network request. Client initialization,
callback construction, span start/finalization, exporter, and flush failures are
fail-open and never fail an AI request.

## Privacy controls

Trace inputs and outputs are redacted before export. The redactor removes API keys,
bearer/JWT/OAuth tokens, passwords, database/proxy credentials, email addresses,
embedding vectors, and base64 data URLs. Very large strings are truncated. Raw
artifact bodies and vectors must not be added to custom metadata.

Authorized LangSmith workspace members can inspect traces. ResearchTube users do
not receive LangSmith credentials, raw trace links, or trace APIs.

## Validation account and workflow

Create a normal ResearchTube account with username `langsmith_test`; no administrator
role is required. In local or staging, run:

1. Successful and deliberately failed YouTube research.
2. Streaming and non-streaming chat in `none`, `all`, and `video` scopes.
3. A hybrid RAG query with results and one with no useful evidence.
4. Web search plus Python and C++ sandbox calls.
5. OpenAI success and a forced OpenAI-to-Gemini fallback.
6. An SSE request that disconnects before completion.

Filter `metadata.username:"langsmith_test"` and verify:

- Research traces show all seven LangGraph nodes.
- Chat turns share one `session_id` thread.
- Provider attempts identify model, provider, outcome, and fallback status.
- RAG spans show candidate/result counts, ranks, and filters without vectors.
- Successful, error, and cancelled outcomes are distinguishable.
- No secret, email, raw vector, or base64 payload appears.

## Testing

Unit tests always set `LANGSMITH_TRACING=false` and must not contact LangSmith.
Observability tests cover metadata construction, redaction, disabled operation,
research RunnableConfig propagation, chat thread/user correlation, provider fallback,
and SSE success/error/cancellation. Run the suite using:

```bash
pytest -W error::RuntimeWarning
docker compose exec -T api pytest -W error::RuntimeWarning
```

Recommended production dashboards track errors by username, trace volume, P50/P95
latency, token/cost trends, provider fallback rate, empty retrieval, graph-node
failures, streaming cancellations, and tool failures.
