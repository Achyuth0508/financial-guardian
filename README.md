# Financial Guardian

An AI-assisted financial compliance and risk-intelligence platform (portfolio project).
It helps human reviewers investigate suspicious transaction patterns. **It never makes
consequential decisions on its own.** All customers, transactions and documents are synthetic.

> **Status: Phases 1–7 complete.** Monitoring and an Isolation Forest model, a deterministic rules engine,
> Qdrant-backed hybrid retrieval with a grounded policy assistant, a LangGraph investigation agent
> with a fully traced, validated output, human review and escalation, report export, a
> hash-chained audit log, and evaluations tracked in MLflow. See [docs/PROGRESS.md](docs/PROGRESS.md).

## What it does

1. **Monitoring.** Synthetic transactions are scored by 8 deterministic rules and an Isolation Forest. The two signals are kept separate.
2. **Cases.** Indicators are grouped into investigations and ranked in a review queue.
3. **Evidence and policies.** Documents are chunked, embedded locally (FastEmbed) and stored in Qdrant with access-scope payloads. The policy assistant answers only from retrieved passages, with verified quotes, and says so when nothing relevant exists.
4. **AI investigation.** A LangGraph workflow gathers evidence with 9 read-only tools, drafts a structured report, then checks every citation, quote and number against what the tools returned. Deterministic guardrails apply on top. The result is handed to a human.
5. **Human decision.** Reviewers approve, request information or escalate, under a state machine with role checks. Every action is audited.
6. **Reporting.** JSON and PDF reports built from stored records, execution histories, and audit-chain verification.

## Quick start

Prerequisites: Docker Desktop (running) and Git. Node 22 and Python 3.12 are only needed
for work outside containers.

```bash
cp .env.example .env            # then replace every "change-me" value
docker compose up -d --build    # postgres, qdrant, mlflow, api, web
docker compose exec api python -m app.scripts.seed_users   # synthetic reviewer accounts
docker compose exec api python -m app.scripts.seed_demo    # synthetic data, model training, detection (~2 min)
docker compose exec api python -m app.scripts.seed_documents  # policies + case evidence into Postgres and Qdrant
```

`GEMINI_API_KEY` in `.env` enables the AI investigation and generated policy answers. Without it,
the policy assistant falls back to extractive answers (quoted passages), and starting an AI
investigation returns 503. Everything else works offline.

| Service | URL |
|---|---|
| Web app | http://localhost:3010 |
| API docs (OpenAPI) | http://localhost:8010/docs |
| API readiness | http://localhost:8010/api/v1/health/ready |
| MLflow | http://localhost:5000 |
| Qdrant dashboard | http://localhost:6333/dashboard |

Ports 8010 and 3010 are used because 8000 and 3000 are often taken. Change `API_PORT` and
`WEB_PORT` in `.env` if needed.

Demo logins: `admin@`, `analyst@`, `senior@`, `auditor@demo.financial-guardian.example`, all
with the `DEMO_USER_PASSWORD` from your `.env`.

## Tests and evaluation

```bash
docker compose exec api pytest              # backend: unit, API, RAG, agent, audit, security (no network)
cd frontend && npm run test:docker          # component tests (Vitest) in a Node container
cd frontend && npx playwright test          # end-to-end against the running stack (http://localhost:3010)
docker compose exec api python -m app.evaluation.agent_eval   # live agent evaluation → MLflow (calls Gemini)
```

The Isolation Forest evaluation runs as part of training (`seed_demo`, or Admin → Train). Results
are in [MODEL_EVALUATION.md](docs/MODEL_EVALUATION.md) and in MLflow.

To reset demo data: `Get-Content docker/postgres/reset-demo-data.sql | docker compose exec -T postgres psql -U fg_owner -d financial_guardian`, then rerun `seed_demo`.

Tests run against a real Postgres test database (`financial_guardian_test`) because they check
Postgres-specific behaviour (advisory locks, triggers, role grants).

## Documentation

- [ARCHITECTURE.md](docs/ARCHITECTURE.md): system design and decisions
- [DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md): schema and DB roles
- [SECURITY.md](docs/SECURITY.md): authentication, RBAC, audit log and its limitations
- [API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md): endpoints
- [INTERVIEW_PREPARATION.md](docs/INTERVIEW_PREPARATION.md): questions based on this code
- [PROGRESS.md](docs/PROGRESS.md): phase log

- [ML_PIPELINE.md](docs/ML_PIPELINE.md) / [MODEL_EVALUATION.md](docs/MODEL_EVALUATION.md): ML and agent evaluation, measured results
- [QDRANT_GUIDE.md](docs/QDRANT_GUIDE.md): collections, payloads, hybrid retrieval, thresholds
- [AGENT_WORKFLOW.md](docs/AGENT_WORKFLOW.md): the LangGraph graph, tools, validation and guardrails
