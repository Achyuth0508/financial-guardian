# Architecture

## Shape: a modular monolith

```
Browser ─► Next.js (web, :3010) ─► FastAPI (api, :8010) ─┬─► PostgreSQL  (relational source of truth)
                                                         ├─► Qdrant      (vectors + payloads)  [Phase 4]
                                                         ├─► MLflow      (experiment tracking) [Phase 3]
                                                         └─► Gemini API  (LLM + embeddings)    [Phase 4–5]
```

There is one FastAPI deployable, with internal packages that have clear boundaries:

| Package | Responsibility | Status |
|---|---|---|
| `app/api/v1` | HTTP routers: validation, auth dependencies, no business logic | Phase 1 |
| `app/security` | Password hashing, JWT, permission checks | Phase 1 |
| `app/audit` | Hash-chained append-only audit writer and verifier | Phase 1 |
| `app/jobs` | Background job contract, registry, executor, in-process runner | Phase 1 |
| `app/models` | SQLAlchemy ORM | Phase 1 (foundation tables) |
| `app/rules`, `app/ml` | Deterministic rules, Isolation Forest | Phase 3 |
| `app/rag` | Extraction, chunking, embedding, Qdrant retrieval | Phase 4 |
| `app/agent` | LangGraph investigation graph and controlled tools | Phase 5 |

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
