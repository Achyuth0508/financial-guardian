# API Documentation

Base URL: `http://localhost:8010/api/v1`. The interactive OpenAPI docs are at `http://localhost:8010/docs`.

Authentication uses the `fg_access` httpOnly cookie (set by login) or `Authorization: Bearer <token>`.

| Method | Path | Permission | Description |
|---|---|---|---|
| GET | `/health` | none | Liveness: the process is up |
| GET | `/health/ready` | none | Readiness: actually queries Postgres (schema version), Qdrant `/readyz` and MLflow `/health`, with latencies |
| POST | `/auth/login` | none | `{email, password}` → token + user. Sets the cookie. Audited. |
| POST | `/auth/logout` | none | Clears the cookie |
| GET | `/auth/me` | authenticated | The current user, their role and permissions |
| GET | `/jobs/{id}` | `jobs:read` | Job status, result or error. Your own jobs only, unless you have `cases:read_all` |
| GET | `/audit/events?limit&before_id` | `audit:read` | Newest first, keyset pagination |
| GET | `/audit/verify` | `audit:read` | Recomputes the hash chain. Returns `ok`, count, head hash, first invalid id and reason |

Errors: `401` not authenticated, `403` missing permission, `404` not found or not yours, `422`
validation error, `500` generic (details are logged on the server only).
