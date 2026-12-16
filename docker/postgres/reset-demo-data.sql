-- Wipe synthetic monitoring/case data so the demo can be re-seeded.
-- Must run as the owner role; the application role deliberately cannot do this.
-- Users, roles, rules config and the audit log are kept (audit history is append-only).
--   docker compose exec -T postgres psql -U fg_owner -d financial_guardian < docker/postgres/reset-demo-data.sql
TRUNCATE escalations, reviewer_actions, risk_indicators, investigations, transaction_scores,
         model_runs, transactions, ingestion_batches, counterparties, customer_profiles, customers, jobs
RESTART IDENTITY CASCADE;
