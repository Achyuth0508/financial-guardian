# Progress Log

## Phase 1: Foundation ✅ (2026-12-17)

**Built:** Docker Compose stack (Postgres 16, Qdrant 1.20.4, MLflow 3.18.1, FastAPI, Next.js 16),
configuration, least-privilege DB roles, Alembic baseline migration, JWT + Argon2 auth, RBAC,
background job layer, hash-chained append-only audit log, health and readiness endpoints,
a system-status web page, and a synthetic user seed script.

**Verified:**
- `docker compose up -d --build` starts all 5 services. Readiness reports all three
  dependencies as reachable, using real checks.
- `GET /system-status` (web) renders live readiness data from the API.
- Logged in as the seeded auditor, `GET /audit/verify` returned `ok: true` over 5 real events.
- `pytest`: **31 passed** (9 API, 13 audit, 4 jobs, 5 security).

**Known gaps:** no login rate limiting yet; no CSRF token (relies on SameSite=Strict); no
frontend tests yet (the frontend is a single status page); audit-chain limitations as listed
in SECURITY.md.

**Next:** Phase 2, the enterprise UI shell and Command Center.

## Phase 3: Transaction monitoring and traditional ML ✅ (2026-12-17)

(Built before the Phase 2 UI, because the UI needs real data to show.)

**Built:** seeded synthetic generator (6 labelled patterns), validated CSV ingestion,
leakage-free features, Isolation Forest train/score/explain, 8-rule configurable engine,
evaluation (P/R/F1/PR-AUC, confusion matrices, per-pattern recall, IF vs rules vs union/intersection)
logged to MLflow, case generation with priority scoring, review state machine (approve /
request info / escalate / resolve, with an SLA from config), and `seed_demo`.

**Verified:** model run #1 metrics are in [MODEL_EVALUATION.md](MODEL_EVALUATION.md); detection created 124 cases.

## Phase 2: Enterprise UI ✅ (2026-12-17)

**Built:** dark-navy app shell (sidebar with live Data Boundary Controls, header with live
readiness), Command Center (queue, AI summary panel, approval lane, reviewer confidence,
escalations, pilot metrics), Review Queue (filter, sort, paging), investigation detail (indicators,
transactions, activity chart, action history), Intelligence (model evaluation and transaction
explorer with CSV upload), Human Oversight, Escalations, Reporting & Audit (chain verify), Admin
(rules editor, jobs). Login goes through a same-origin proxy with an httpOnly cookie.

**Honest placeholders (not faked):** Evidence Center, Policies, and the AI summary text all say
they come with Phases 4 and 5.

**Verified:** backend `pytest` **63 passed**; frontend `tsc` clean; Vitest **7 passed** (run in
Docker, because Windows Application Control blocks the rolldown native binary on the host); production
`web` image builds and serves.

**Known gaps:** no Playwright e2e yet (Phase 7); no login rate limit yet.

## Phase 4: Qdrant and RAG ✅ (2026-12-17)
Document pipeline (extract → clean → chunk → local FastEmbed dense + BM25 sparse → Qdrant named
vectors), three collections with payload indexes, server-built access filters, hybrid retrieval with RRF and
a calibrated relevance gate, grounded policy assistant with verbatim citation checks, Evidence Center, and
Policies pages. See QDRANT_GUIDE.md.

## Phase 5: Agentic investigation ✅ (2026-12-17)
LangGraph graph with 9 nodes and 2 conditional edges, 9 read-only tools with strict argument validation, an
evidence registry, structured report, validation of refs, quotes and numbers, deterministic guardrails, a
per-step trace in the UI, reviewer feedback on AI output, and Command Center panels driven by the latest run.
See AGENT_WORKFLOW.md.

## Phase 6: Evidence, audit and reporting ✅ (2026-12-17)
JSON and PDF report export from stored records (audited, content SHA-256), execution history (AI runs, tool
executions, model calls, reviewer activity), retention purge trigger, and export buttons on case pages.

## Phase 7: Evaluation, security, deployment ✅ (2026-12-17)
- Live agent evaluation in MLflow: 5 of 6 cases completed, citation validity 0.987, 0 policy violations, injection resisted (MODEL_EVALUATION.md).
- Login throttling and per-user AI rate limits; security suite (401 on 21 routes, role matrix, throttling, input limits).
- Playwright end-to-end tests (5) against the production web container.
- Interrupted agent runs are now marked failed at startup.
- **Final test status:** backend pytest 137 passed; Vitest 9 passed; Playwright 5 passed.
