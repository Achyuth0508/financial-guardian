# Financial Guardian

An AI-assisted financial compliance and risk-intelligence platform (portfolio project).
It helps human reviewers investigate suspicious transaction patterns. **It never makes
consequential decisions on its own.** All customers, transactions and documents are synthetic.

> **Status: Phases 1–3 complete (foundation, UI, monitoring + ML).** See [docs/PROGRESS.md](docs/PROGRESS.md) for what
> exists today. Features described in the architecture but not yet built are marked as planned.

## Quick start

Prerequisites: Docker Desktop (running) and Git. Node 22 and Python 3.12 are only needed
for work outside containers.

```bash
cp .env.example .env            # then replace every "change-me" value
docker compose up -d --build    # postgres, qdrant, mlflow, api, web
docker compose exec api python -m app.scripts.seed_users   # synthetic reviewer accounts
docker compose exec api python -m app.scripts.seed_demo    # synthetic data, model training, detection (~2 min)
```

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

## Tests

```bash
docker compose exec api pytest -v          # backend (needs the stack running)
cd frontend && npm run test:docker         # frontend component tests in a Node container
```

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

- [ML_PIPELINE.md](docs/ML_PIPELINE.md) / [MODEL_EVALUATION.md](docs/MODEL_EVALUATION.md): ML and measured results

Planned with later phases: AGENT_WORKFLOW.md, QDRANT_GUIDE.md.
