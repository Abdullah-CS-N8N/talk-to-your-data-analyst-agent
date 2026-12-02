-- =====================================================================
-- NEXORA — 001: extensions and schemas
-- Contract: v1.4.1, sections 2, 5.5, 6.4
-- Run as: postgres (Supabase SQL editor or migration runner)
-- =====================================================================

-- Supabase keeps extensions in the "extensions" schema.
CREATE SCHEMA IF NOT EXISTS extensions;

CREATE EXTENSION IF NOT EXISTS vector   WITH SCHEMA extensions;  -- pgvector (RAG)
CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA extensions;  -- hashing helpers
-- pg_cron must live in pg_catalog on Supabase. If this line fails,
-- enable "pg_cron" in Dashboard > Database > Extensions and re-run.
CREATE EXTENSION IF NOT EXISTS pg_cron  WITH SCHEMA pg_catalog;  -- 30-day retention job

-- analytics: the ONLY place the AI (WF-3) can read. No PII, no raw tables.
-- ops:       monitoring views, cost prices and internal functions.
CREATE SCHEMA IF NOT EXISTS analytics;
CREATE SCHEMA IF NOT EXISTS ops;

COMMENT ON SCHEMA analytics IS 'Read-only views for the SQL Analyst (WF-3). No PII. Not exposed in the Data API.';
COMMENT ON SCHEMA ops       IS 'Monitoring views, model prices and internal NEXORA functions.';

-- Nobody gets these schemas by default.
REVOKE ALL ON SCHEMA analytics FROM PUBLIC;
REVOKE ALL ON SCHEMA ops       FROM PUBLIC;
