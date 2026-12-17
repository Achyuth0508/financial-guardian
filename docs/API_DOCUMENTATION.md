# API Documentation

Base URL: `http://localhost:8010/api/v1`. The interactive OpenAPI docs are at `http://localhost:8010/docs`.

Authentication uses the `fg_access` httpOnly cookie (set by login) or `Authorization: Bearer <token>`.
The browser never calls the API directly. It calls the Next.js proxy at `/api/proxy/<path>`, which
adds the token server-side, allows only known path prefixes, and rejects cross-origin writes.

Errors: `401` not authenticated, `403` missing permission, `404` not found or not visible to you
(used instead of 403 for other people's resources, so their ids can't be probed), `409`
conflicting state, `422` validation error, `429` rate limited (`Retry-After` header), `503` a
dependency is unavailable (Qdrant, or the language model is not configured).

## Health and auth
| Method | Path | Permission | Description |
|---|---|---|---|
| GET | `/health` | none | Liveness |
| GET | `/health/ready` | none | Readiness: queries Postgres, Qdrant and MLflow, with latencies |
| GET | `/health/boundary` | none | Data-boundary facts shown in the sidebar (where AI processing happens, retention, access control) |
| POST | `/auth/login` | none | `{email, password}` → token + user. Sets the cookie. Audited. **5 failures per account per 5 min → 429** |
| POST | `/auth/logout` | none | Clears the cookie |
| GET | `/auth/me` | authenticated | Current user, role, permissions |

## Cases and review
| Method | Path | Permission | Description |
|---|---|---|---|
| GET | `/investigations` | `cases:read` | Filter by status, risk_category, review_type, q and assigned; sort; paginate. Analysts see unassigned and their own cases only |
| GET | `/investigations/{ref}` | `cases:read` | Case detail: customer, indicators, flagged transactions, activity, actions, escalation, available actions |
| POST | `/investigations/{ref}/actions` | `cases:review` | `{action, reason, notes?, outcome?}`. State machine enforced and the row locked. High-risk approvals need a senior reviewer. Audited |
| GET | `/escalations?status=open\|resolved\|all` | `cases:read` | With SLA due dates from `ESCALATION_SLA_HOURS` |
| GET | `/reviewer-actions` | `cases:read_all` | Recent reviewer activity across cases |
| GET | `/metrics/pilot` | `cases:read` | Pilot metrics, computed from records at request time |

## Transactions, rules and models
| Method | Path | Permission | Description |
|---|---|---|---|
| GET | `/transactions` | `cases:read` | Filter by customer, amount, date, category and channel |
| GET | `/transactions/facets` | `cases:read` | Filter options |
| POST | `/transactions/upload` | `documents:write` | CSV ingestion (validated, size-limited) |
| GET | `/transactions/batches` | `cases:read` | Ingestion history |
| GET | `/rules` · PATCH `/rules/{id}` | read · `admin:manage` | Rule configs. Updates are versioned, validated and audited |
| GET | `/models` | `cases:read` | Model runs with evaluation metrics |
| POST | `/monitoring/train` · `/monitoring/detect` | `admin:manage` | Background jobs (202 + job id) |
| GET | `/jobs/{id}` | `jobs:read` | Job status and result |

## Documents, policies and retrieval (Qdrant)
| Method | Path | Permission | Description |
|---|---|---|---|
| POST | `/documents` | `documents:write` | Multipart upload (PDF, TXT, CSV, MD; ≤ `MAX_UPLOAD_MB`). Type is sniffed, not trusted. Ingested in the background |
| GET | `/documents` | `documents:read` | List and filter. Access scope is enforced |
| GET | `/documents/{uuid}` | `documents:read` | Metadata, chunks and injection flags |
| GET | `/documents/{uuid}/file` | `documents:read` | Original file (`nosniff`, restrictive CSP) |
| DELETE | `/documents/{uuid}` | `documents:write` | Needs a reason. Blocked for policies and legal holds. Keeps a tombstone and removes the vectors |
| POST | `/documents/{uuid}/verify` · `/reindex` | `documents:write` | Mark as verified · re-embed |
| POST | `/documents/search` | `documents:read` | Hybrid dense + BM25 search with server-side access filters |
| GET | `/investigations/{ref}/evidence` | `cases:read` | A case's documents |
| GET | `/policies` · POST `/policies/ask` | `cases:read` | Policy list · grounded Q&A (`no_match`, `generated` or `extractive`), with validated citations. **Rate limited: 20 per user per minute** |

## AI investigation (LangGraph)
| Method | Path | Permission | Description |
|---|---|---|---|
| POST | `/investigations/{ref}/agent-runs` | `cases:review` | Starts a run (202). 409 if one is already active, 503 if no model is configured. Rate limited |
| GET | `/investigations/{ref}/agent-runs` | `cases:read` | Run history for the case |
| GET | `/agent/runs/{id}` | `cases:read` | Full trace: steps (tool, args, result, refs, status, duration), citation checks, model calls, guardrails, coverage, resolved links |
| POST | `/agent/runs/{id}/review` | `cases:review` | Reviewer's verdict on the AI output (`useful`, `partially_useful` or `incorrect`). Does not change the case |

## Reporting, audit and admin
| Method | Path | Permission | Description |
|---|---|---|---|
| GET | `/investigations/{ref}/report?format=json\|pdf` | `cases:read` | Exported report built from stored records, with a content SHA-256. Audited (`report.exported`) |
| GET | `/reporting/agent-runs` · `/tool-executions` · `/llm-calls` | `audit:read` | Execution histories |
| GET | `/audit/events?limit&before_id` | `audit:read` | Hash-chained events, newest first |
| GET | `/audit/verify` | `audit:read` | Recomputes the chain |
| POST | `/admin/retention/purge` | `admin:manage` | Runs the retention job (202 + job id) |
