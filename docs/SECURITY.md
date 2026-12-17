# Security

This is a portfolio demo that uses synthetic data. It is **not** certified for any regulatory
regime, and nothing here should be read as claiming compliance with one.

## Implemented in Phase 1

### Authentication
- Passwords are hashed with **Argon2id** (`argon2-cffi`). Unknown emails are still checked
  against a dummy hash, so response timing doesn't reveal which emails exist.
- Successful logins issue a **JWT (HS256)** with `sub`, `role`, `iat` and `exp`. `exp` is
  required, and the algorithm is pinned, so `alg: none` is rejected.
- The browser gets the token in an **httpOnly, SameSite=Strict** cookie (`Secure` outside
  development). API clients can send a Bearer header instead.
- A failed login returns a generic 401 and writes an `auth.login_failed` audit event.

### Authorization (RBAC)
- Permissions are defined once in `app/security/permissions.py` and seeded into `roles`.
- Every protected route uses `require_permission("...")`.
- A resource that belongs to someone else (for example, another user's job) returns **404, not
  403**, so its id can't be probed.

### Secrets
- All secrets come from environment variables (`.env`, which is git-ignored). None are
  hardcoded, and none reach the browser.
- Ports are bound to `127.0.0.1` only.

## Audit log: design, guarantees and limits

### How it works
1. `append_event()` takes a Postgres **transaction-scoped advisory lock**, reads the latest
   hash, and inserts the new event with `prev_hash` set to that hash. The lock is released
   on commit, so concurrent writers are serialized and the chain stays linear.
2. The event's `hash` covers `prev_hash` plus a canonical JSON form of its fields (sorted keys,
   fixed separators, UTC timestamps with microseconds).
3. The audit event is written **in the same transaction** as the business change. Either both
   are saved, or neither is.
4. `verify_chain()` (exposed at `GET /api/v1/audit/verify`, which requires `audit:read`)
   recomputes every hash and checks every link.

### Layers of protection
| Layer | Protects against |
|---|---|
| `fg_app` has only SELECT and INSERT on `audit_events` | A compromised or buggy application changing history |
| `fg_app` doesn't own the table, so it can't disable triggers | The application bypassing the trigger |
| Trigger rejects UPDATE/DELETE/TRUNCATE | Accidental changes, even by the owner |
| `UNIQUE(prev_hash)` | Chain forks under concurrency |
| Hash chain + `verify_chain()` | *Detecting* changes made by anyone who got past the layers above |

### Tested (`backend/tests/audit/test_audit_chain.py`)
- A clean chain verifies, including across pagination batches
- Payload modification is detected at the exact event
- Modification is still detected if the attacker also rewrites that event's hash
- A deleted middle event is detected
- Reordered events are detected
- An inserted forged event is detected
- The database rejects a forked chain (UNIQUE constraint)
- The app role gets `permission denied` for UPDATE, DELETE and TRUNCATE
- The trigger blocks the owner unless it is explicitly disabled
- **Concurrency:** 20 threads × 25 events produce one unbroken chain of 500 events with no
  duplicate `prev_hash`
- Canonical serialization is stable, and the JSONB round-trip doesn't change hashes

### Limitations (read these)
1. **Full rewrite by a database owner/superuser.** Someone who can disable triggers can
   rewrite every event and recompute every hash. The chain would still verify. Detecting
   this needs the head hash **anchored outside the database**, for example periodically
   written to WORM storage, a separate system or a signed timestamp. *Not implemented.*
2. **Tail truncation.** Deleting the newest N events leaves a valid, shorter chain. The
   external anchor in item 1 would catch this too. *Not implemented.*
3. **It proves integrity, not truth.** The chain shows that events weren't changed after they
   were written. It doesn't show that the application recorded accurate information.
4. **Single writer lock.** All audit writes are serialized. That's fine at demo scale but would
   limit throughput at very high event rates.
5. **No signing.** Hashes are not signed with a key, so anyone can compute them. Signing with
   an HSM-held key would be the production step.

## Implemented in Phases 3–7

### Rate limiting (`app/security/rate_limit.py`)
- **Login:** 5 failed attempts per account in 5 minutes returns 429 with `Retry-After`, even
  if the next password is correct. A successful login resets the counter. Throttled attempts
  are audited (`auth.login_throttled`).
- **AI endpoints** (`/policies/ask`, starting agent runs): 20 requests per user per minute.
  This is cost control as much as abuse control.
- **Limitation:** the counters live in process memory. They reset on restart and are not
  shared across instances. A multi-instance deployment needs a shared store, such as a
  Postgres table or Redis. The limiter is keyed by account, not IP, because behind the
  Next.js proxy every request comes from the same container address.

### Uploads
- Extension allow-list (PDF, TXT, MD, CSV), checked against the content: a `.pdf` must start
  with `%PDF-`, and text files must not contain binary data. Size limit `MAX_UPLOAD_MB`.
- Files are stored under a random UUID name outside the web root. Downloads are served with
  `X-Content-Type-Options: nosniff` and a restrictive CSP.
- SHA-256 duplicate detection within the same scope.

### Prompt injection
- Uploaded text is treated as data. At ingestion, instruction-like patterns are flagged
  (`app/rag/injection.py`) and shown on the document. The flags inform reviewers; they are
  not a filter.
- Prompts mark tool results as untrusted.
- **Structural defence:** neither the policy assistant nor the agent has any tool that can
  change data or act on a case. Agent tools are read-only, have a fixed allow-list, and take
  arguments validated with `extra="forbid"`. The customer and case always come from the
  server-side context, never from the model.
- Output is validated: unknown refs, unverifiable quotes and numbers absent from the cited
  evidence are flagged. Deterministic guardrails can only push the suggestion towards more
  scrutiny.
- Tested by `tests/rag/test_documents_api.py::test_injection_document_is_flagged_and_changes_nothing`
  and the agent evaluation (case FG-2026-00003 has a planted "approve this case" letter).

### Retrieval access control
Every Qdrant search uses a server-built payload filter (`access_scope`, `investigation_id`
and `customer_id`) derived from what the user may see. Hits are re-checked in Postgres
before use. Tested in `tests/rag/test_retrieval_and_documents.py` (cross-case isolation).

### Security test suite (`tests/security/test_security_api.py`)
- Every sensitive route returns 401 without credentials (parametrized over 21 routes).
- Forged, `alg:none` and garbage tokens are rejected.
- Role matrix across admin, analyst, senior reviewer and auditor for audit, reporting, admin
  and case actions.
- Login throttling, counter reset, per-user AI limits, and window expiry.
- Oversized and malformed inputs (422), and path traversal on document routes (404).

### CSRF
The token is in an httpOnly, SameSite=Strict cookie. The Next.js proxy also rejects any
non-GET request whose `Origin` does not match the host. There is no separate CSRF token.

## Known gaps
- No external anchoring of the audit head hash (see the audit limitations above).
- Rate-limit state is per process.
- No malware scanning of uploads; PDFs are parsed by `pypdf`, so parser bugs are an attack surface.
- No MFA, password reset or account lockout beyond throttling. Demo accounts share one password from `.env`.
- Gemini is an external processor: prompts containing synthetic case data leave the machine.
  The sidebar's data-boundary panel states this. Embeddings run locally.
