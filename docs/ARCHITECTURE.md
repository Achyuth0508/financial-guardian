# Architecture

## Shape: a modular monolith

```
Browser ─► Next.js (web, :3010) ─► FastAPI (api, :8010) ─┬─► PostgreSQL  (relational source of truth)
                                                         ├─► Qdrant      (dense + sparse vectors, payloads)
                                                         ├─► MLflow      (experiments: Isolation Forest, agent eval)
                                                         └─► Gemini API  (LLM only; embeddings run locally with FastEmbed)
```

There is one FastAPI deployable, with internal packages that have clear boundaries:

| Package | Responsibility |
|---|---|
| `app/api/v1` | HTTP routers: validation, auth dependencies, no business logic |
| `app/security` | Password hashing, JWT, permission checks, rate limiting |
| `app/audit` | Hash-chained append-only audit writer and verifier |
| `app/jobs` | Background job contract, registry, executor, in-process runner |
| `app/models` | SQLAlchemy ORM |
| `app/data_gen` | Synthetic customers, transactions, policies and evidence PDFs (seeded, reproducible) |
| `app/rules`, `app/ml` | Deterministic rules engine; Isolation Forest features, training, evaluation |
| `app/services` | Business logic: ingestion, monitoring, case generation, workflow, documents, reports |
| `app/rag` | Extraction, chunking, injection flags, embeddings, Qdrant store, hybrid retrieval, citations, policy Q&A |
| `app/llm` | Gemini client (with fallback model), a fake LLM for tests, call recorder |
| `app/agent` | LangGraph investigation graph, controlled tools, validation and guardrails ([AGENT_WORKFLOW.md](AGENT_WORKFLOW.md)) |
| `app/evaluation` | Agent evaluation set and script (MLflow) |

Frontend (`frontend/`): Next.js App Router pages under `app/(app)/`, one folder per sidebar
route plus `investigations/[ref]`; reusable panels in `components/` (`command-center`,
`agent`, `documents`, `investigation`, `fg` for shared primitives, `ui` for shadcn/ui). All
data comes from the API through `lib/client-api.ts` → `/api/proxy`.

## Request flow for an AI investigation

```
UI "Run" ─► POST /investigations/{ref}/agent-runs ─► create AgentRun (queued) ─► JobRunner.submit("agent.investigate")
                                                                                         │
            UI polls GET /agent/runs/{id} every 2 s ◄── agent_steps rows committed per step ◄── LangGraph graph
                                                                                         │
                                                             validate → awaiting_review (human decides)
```

**Why not microservices?** One developer and one demo environment. Separate services would add
network failure modes, deployment work and distributed tracing without any benefit at this
scale. The package boundaries keep a later split possible.

## Background jobs

```
router ──submit(job_type, payload)──► JobRunner (Protocol)
                                         │  InProcessJobRunner (MVP): ThreadPoolExecutor
                                         ▼
                                   execute_job(job_id)  ──► registry[job_type](payload, session)
                                         │
                                         └─► jobs table (status, result, error) + audit event
```

- The `jobs` table is the source of truth for status. The UI polls `GET /api/v1/jobs/{id}`.
- Handlers are plain functions of `(payload, session)` and don't import FastAPI.
- **Replacing the runner:** to move to a persistent queue (RQ, Celery, or a Postgres
  `FOR UPDATE SKIP LOCKED` worker), you write one new `JobRunner.submit()` and a worker loop
  that calls `execute_job()`. Routers and handlers stay unchanged.
- **Why a thread pool and not `BackgroundTasks`?** `BackgroundTasks` is tied to an HTTP
  response object. A runner object can be called from routers, startup code or other jobs.
- **Known limitation:** jobs are lost if the process restarts. At startup,
  `recover_interrupted_jobs()` marks them `failed` so the UI never shows a job stuck in
  "running" forever. It runs on a single API instance only.

## Configuration

`app/config.py` uses pydantic-settings. Values come from environment variables, which Docker
Compose injects from `.env`. Secrets (DB passwords, JWT secret, Gemini key) live only on the
server. The browser talks to Next.js, and Next.js calls the API server-side using `API_INTERNAL_URL`.

## Database roles

- `fg_owner` owns the tables and runs Alembic migrations.
- `fg_app` is what the running API uses. It has no UPDATE, DELETE or TRUNCATE on
  `audit_events` and cannot disable triggers. See [SECURITY.md](SECURITY.md).
