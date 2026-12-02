-- =====================================================================
-- Login settings test. Run it LOGGED IN AS nexora_readonly (not SET ROLE):
--   psql "$SUPABASE_DB_READONLY_URL" -f db/tests/login_settings.sql
-- Expected: statement_timeout = 8s, default_transaction_read_only = on,
-- a write fails with 25006 or 42501, and pg_sleep(9) is cancelled (57014)
-- if pg_sleep is still callable.
-- =====================================================================
SELECT current_user,
       current_setting('statement_timeout')             AS statement_timeout,
       current_setting('default_transaction_read_only') AS default_read_only,
       current_setting('search_path')                   AS search_path;
SELECT count(*) FROM analytics.v_sales;
\echo 'Next statement must fail (read-only / no privilege):'
UPDATE analytics.v_properties SET status = 'sold' WHERE property_id = 1;
\echo 'Next statement must fail (timeout 57014 or permission 42501):'
SELECT pg_sleep(9);
