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

## Planned (later phases)

customers, customer_profiles, counterparties, transactions, transaction_scores, compliance_rules,
risk_indicators, investigations, documents, document_chunks, evidence_records, policy_documents,
agent_runs, agent_steps, tool_calls, llm_calls, citation_checks, reviewer_actions, escalations,
model_runs. Each will be added in its own migration in the phase that uses it.
