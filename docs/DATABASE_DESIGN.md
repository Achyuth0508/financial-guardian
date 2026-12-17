# Database Design

PostgreSQL 16 holds all relational data. The schema is managed by Alembic (`backend/alembic/versions`).
Qdrant (added in Phase 4) stores only vectors and their payloads, never relational records.

## Implemented (migration `0001_foundation`)

| Table | Purpose | Key constraints |
|---|---|---|
| `roles` | admin, analyst, senior_reviewer, auditor, plus a permission list (JSONB) | `name` unique. Seeded from `app/security/permissions.py` |
| `users` | Synthetic reviewer accounts (Argon2id password hashes) | `email` unique, FK → roles |
| `jobs` | Background job status, payload, result and error | UUID PK, `job_status` enum, indexes on type and status |
| `audit_events` | Append-only hash-chained event log | `prev_hash` UNIQUE, `hash` UNIQUE, triggers block UPDATE/DELETE/TRUNCATE |

### `audit_events` in detail

| Column | Notes |
|---|---|
| `id` BIGSERIAL | Chain order |
| `ts` timestamptz | Set by the application and included in the hash |
| `actor_id` | Nullable for system events |
| `event_type`, `entity_type`, `entity_id` | What happened to what |
| `payload` JSONB | Event details, canonicalised before hashing |
| `prev_hash` | Hash of the previous event (64 zeros for the first event) |
| `hash` | `SHA-256(prev_hash + "\n" + canonical_json(fields))` |

`UNIQUE(prev_hash)` means two events can never claim the same predecessor. A fork in the chain
is therefore impossible at the database level, even if the application lock had a bug.

## Later migrations

| Migration | Tables |
|---|---|
| `0002_monitoring_cases` | `customers`, `customer_profiles`, `counterparties` (with a synthetic watchlist flag), `transactions`, `ingestion_batches`, `transaction_scores`, `model_runs`, `compliance_rules` (versioned config), `investigations`, `risk_indicators` (source = rule or ml, kept separate), `reviewer_actions` (append-only), `escalations` (with `due_at`) |
| `0003_documents_rag` | `documents` (sha256, scope, status, verification, injection flags, retention, tombstone fields), `document_chunks` (text, page, section, Qdrant point id), `policy_documents` (code, version, topic), `evidence_records` (document ↔ case link), `llm_calls` (append-only) |
| `0004_agent_trace` | `agent_runs` (status, model, prompt version, report, coverage, guardrails), `agent_steps`, `citation_checks`, `agent_reviews` (append-only) |

### Grants worth knowing
- `fg_app` has SELECT and INSERT only on `audit_events`, `reviewer_actions`, `llm_calls`,
  `agent_steps`, `citation_checks` and `agent_reviews`. These are histories, so the app can
  add to them but never change them.
- `documents` has no DELETE grant. Deletion sets `deleted_at`, `deleted_by` and
  `deletion_reason` (a tombstone), removes the file and the Qdrant points, and writes an audit
  event.

### Postgres versus Qdrant
Postgres is the source of truth for documents and chunks: text, page and section. Qdrant holds
the vectors plus a payload copy of the filter fields (`document_id`, `customer_id`,
`investigation_id`, `document_type`, `access_scope`, `page_number`, `section`, `source_name`).
Each Qdrant hit is re-checked against Postgres (not deleted, user allowed) before it is used.
A Qdrant collection can be rebuilt from Postgres at any time (`seed_documents --reindex`).
See [QDRANT_GUIDE.md](QDRANT_GUIDE.md).
