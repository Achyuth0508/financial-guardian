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

## Planned in later phases
Upload validation (type, size, sniffing), prompt-injection defences for documents, restricted
agent tools with validated arguments, per-investigation access filters in Qdrant, and login
rate limiting.

**Known gaps today:** no login rate limiting yet, and no CSRF token. The SameSite=Strict cookie
is the current CSRF mitigation.
