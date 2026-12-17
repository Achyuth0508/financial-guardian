// Server-only configuration. API_INTERNAL_URL is the FastAPI address as seen
// from the Next.js server (http://api:8000 in compose, http://localhost:8010 locally).
export const API_URL = process.env.API_INTERNAL_URL ?? "http://localhost:8010";
export const SESSION_COOKIE = "fg_session";
