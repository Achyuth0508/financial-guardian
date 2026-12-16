# Interview Preparation

Each question here is based on code that exists in this repository, with pointers to where it lives.
New sections are added as each phase is built.

## Phase 1: Foundation

### Architecture
1. **Why a modular monolith rather than microservices?** What would make you split out the
   agent or the ML service later? (`docs/ARCHITECTURE.md`)
2. **How would you replace the in-process job runner with a persistent queue?** Which files
   change and which don't? (`app/jobs/base.py`, `executor.py`, `inprocess.py`)
3. **What happens to a running job if the API container restarts?** How does the system make
   that visible? (`recover_interrupted_jobs`)
4. **Why does the job handler get a different DB session from the status-tracking code?**

### Audit log
5. **Walk through `append_event`.** Why is the advisory lock *transaction*-scoped
   (`pg_advisory_xact_lock`) and not session-scoped?
6. **What would go wrong without the lock?** How does `UNIQUE(prev_hash)` act as a second guard?
7. **Why write the audit event in the same transaction as the business change?**
8. **Why canonicalise JSON before hashing?** What would break if you hashed `json.dumps(payload)` directly, given that JSONB reorders keys?
9. **Which attacks does `verify_chain` detect, and which can it never detect?** (tail truncation, full rewrite) How would you close those gaps?
10. **Why is the app's database role different from the migration role?** Why can't `fg_app` simply run `ALTER TABLE ... DISABLE TRIGGER`?
11. **How does the concurrency test show the lock works?** What does the `threading.Barrier` add? (`tests/audit/test_audit_chain.py`)

### Security
12. **Why Argon2id over bcrypt or SHA-256?** What is the dummy-hash trick in `verify_password` for?
13. **What claims does the JWT carry, and how is `alg: none` rejected?**
14. **httpOnly + SameSite=Strict cookie versus storing the token in localStorage:** what threats does each address? What CSRF risk remains?
15. **Why return 404 instead of 403 for another user's job?**

### Testing
16. **Why do the tests use a real Postgres database instead of SQLite or mocks?**
17. **How is the test database reset between tests,** given that `audit_events` can't be truncated? (`conftest.py::clean_db`)
18. **What does the readiness endpoint actually check,** and why is "liveness vs readiness" a useful split in container orchestration?
