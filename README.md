# Financial Guardian

An AI-assisted financial compliance and risk-intelligence platform (portfolio project).
It helps human reviewers investigate suspicious transaction patterns. **It never makes
consequential decisions on its own.** All customers, transactions and documents are synthetic.

> **Status: Phase 1 (Foundation) complete.** See [docs/PROGRESS.md](docs/PROGRESS.md) for what
> exists today. Features described in the architecture but not yet built are marked as planned.

## Quick start

Prerequisites: Docker Desktop (running) and Git. Node 22 and Python 3.12 are only needed
for work outside containers.

```bash
cp .env.example .env            # then replace every "change-me" value
docker compose up -d --build    # postgres, qdrant, mlflow, api, web
docker compose exec api python -m app.scripts.seed_users   # synthetic reviewer accounts
```

| Service | URL |
|---|---|
| Web app (system status) | http://localhost:3010/system-status |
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
docker compose exec api pytest -v
```

Tests run against a real Postgres test database (`financial_guardian_test`) because they check
Postgres-specific behaviour (advisory locks, triggers, role grants).

## Documentation

- [ARCHITECTURE.md](docs/ARCHITECTURE.md): system design and decisions
- [DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md): schema and DB roles
- [SECURITY.md](docs/SECURITY.md): authentication, RBAC, audit log and its limitations
- [API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md): endpoints
- [INTERVIEW_PREPARATION.md](docs/INTERVIEW_PREPARATION.md): questions based on this code
- [PROGRESS.md](docs/PROGRESS.md): phase log

Planned with later phases: AGENT_WORKFLOW.md, QDRANT_GUIDE.md, ML_PIPELINE.md and MODEL_EVALUATION.md.
