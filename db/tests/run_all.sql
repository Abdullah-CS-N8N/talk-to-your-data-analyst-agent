-- =====================================================================
-- NEXORA — run every security test (contract 6.4 acceptance criteria)
--   psql "$SUPABASE_DB_URL_AS_POSTGRES" -f db/tests/run_all.sql
-- Runs as the migration user and switches to each role with SET ROLE.
-- Everything happens in ONE transaction and is ROLLED BACK at the end.
-- NOTE: SET ROLE does not apply the roles' login settings (statement_timeout,
-- read-only); test those with login_settings.sql, logged in AS each role.
-- =====================================================================
\set ON_ERROR_STOP on
BEGIN;
\ir 00_helpers.sql
\ir 10_readonly.sql
\ir 20_audit.sql
\ir 30_ops_read.sql
\ir 40_knowledge_read.sql
\ir 50_ingest.sql
\ir 60_memory.sql
\ir 70_data_api_roles.sql
\ir 80_behaviour.sql
\ir 90_chat_memory.sql

\echo
\echo '===== RESULTS ====='
SELECT test_id, role_name, test, expected, outcome, detail
FROM nexora_test.results ORDER BY id;

\echo '===== SUMMARY ====='
SELECT count(*) FILTER (WHERE outcome = 'PASS') AS passed,
       count(*) FILTER (WHERE outcome = 'FAIL') AS failed,
       count(*) AS total
FROM nexora_test.results;
ROLLBACK;
