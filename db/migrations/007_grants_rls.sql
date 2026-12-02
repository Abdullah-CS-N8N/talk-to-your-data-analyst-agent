-- =====================================================================
-- NEXORA — 007: privileges and Row Level Security
-- Contract: v1.4.1, section 6.4 + D4, D6, D7, D10
--
-- Principle: nobody gets anything by default. Each role gets exactly what
-- its workflow needs, nothing more. RLS is ON for every public table, so
-- the Supabase Data API (anon / authenticated) sees nothing; service_role
-- (Proxy only) keeps BYPASSRLS.
-- =====================================================================

-- ---------------------------------------------------------------------
-- 1. Remove default access
-- ---------------------------------------------------------------------
REVOKE ALL ON public.properties, public.agents, public.customers, public.sales,
              public.documents, public.document_chunks, public.chat_sessions,
              public.audit_log, public.n8n_chat_histories
       FROM PUBLIC;
REVOKE ALL ON ops.model_prices FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA analytics FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA ops       FROM PUBLIC;

-- Supabase grants new public objects to anon / authenticated by default.
-- Take that back for every NEXORA object (skipped where the role does not exist).
DO $$
DECLARE
    r text;
BEGIN
    FOREACH r IN ARRAY ARRAY['anon', 'authenticated'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
            EXECUTE format('REVOKE ALL ON public.properties, public.agents, public.customers, public.sales,
                                          public.documents, public.document_chunks, public.chat_sessions,
                                          public.audit_log, public.n8n_chat_histories FROM %I', r);
            EXECUTE format('REVOKE ALL ON SEQUENCE public.n8n_chat_histories_id_seq FROM %I', r);
            EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA analytics FROM %I', r);
            EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA ops FROM %I', r);
            EXECUTE format('REVOKE ALL ON SCHEMA analytics, ops FROM %I', r);
            EXECUTE format('REVOKE ALL ON FUNCTION public.match_document_chunks(extensions.vector, integer, uuid) FROM %I', r);
            EXECUTE format('REVOKE ALL ON FUNCTION public.replace_document_chunks(uuid, jsonb) FROM %I', r);
            EXECUTE format('REVOKE ALL ON ALL FUNCTIONS IN SCHEMA ops FROM %I', r);
        END IF;
    END LOOP;
END
$$;

-- Try to block pg_sleep for everyone (contract 6.4 test). On Supabase the
-- function belongs to a system role and this may be refused; then the 8 s
-- statement_timeout and the SQL Guard are the defence (see report).
DO $$
BEGIN
    REVOKE EXECUTE ON FUNCTION pg_catalog.pg_sleep(double precision) FROM PUBLIC;
EXCEPTION WHEN insufficient_privilege THEN
    RAISE NOTICE 'pg_sleep could not be revoked (not owner). Relying on statement_timeout + SQL Guard.';
END
$$;

-- ---------------------------------------------------------------------
-- 2. Row Level Security on every public table (no policy = no access)
-- ---------------------------------------------------------------------
ALTER TABLE public.properties         ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.agents             ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.customers          ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.sales              ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.documents          ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.document_chunks    ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.chat_sessions      ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_log          ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.n8n_chat_histories ENABLE ROW LEVEL SECURITY;
ALTER TABLE ops.model_prices          ENABLE ROW LEVEL SECURITY;

-- ---------------------------------------------------------------------
-- 3. nexora_views_owner (NOLOGIN) — reads only what the views need.
--    Never customers, documents, chunks, sessions or memory.
-- ---------------------------------------------------------------------
GRANT USAGE ON SCHEMA public TO nexora_views_owner;
GRANT SELECT ON public.sales, public.properties, public.agents, public.audit_log TO nexora_views_owner;

DROP POLICY IF EXISTS views_owner_read ON public.sales;
CREATE POLICY views_owner_read ON public.sales      FOR SELECT TO nexora_views_owner USING (true);
DROP POLICY IF EXISTS views_owner_read ON public.properties;
CREATE POLICY views_owner_read ON public.properties FOR SELECT TO nexora_views_owner USING (true);
DROP POLICY IF EXISTS views_owner_read ON public.agents;
CREATE POLICY views_owner_read ON public.agents     FOR SELECT TO nexora_views_owner USING (true);
DROP POLICY IF EXISTS views_owner_read ON public.audit_log;
CREATE POLICY views_owner_read ON public.audit_log  FOR SELECT TO nexora_views_owner USING (true);

-- ---------------------------------------------------------------------
-- 4. nexora_readonly (WF-3) — the 3 analytics views ONLY
-- ---------------------------------------------------------------------
GRANT USAGE ON SCHEMA analytics TO nexora_readonly;
GRANT SELECT ON analytics.v_sales, analytics.v_agents, analytics.v_properties TO nexora_readonly;

-- ---------------------------------------------------------------------
-- 5. nexora_audit (WF-1/3/6/7/8) — INSERT on audit_log only (no SELECT, so
--    no RETURNING and no ON CONFLICT DO UPDATE) + the two D7 functions
-- ---------------------------------------------------------------------
GRANT USAGE ON SCHEMA public, ops TO nexora_audit;
GRANT INSERT ON public.audit_log TO nexora_audit;
DROP POLICY IF EXISTS audit_insert ON public.audit_log;
CREATE POLICY audit_insert ON public.audit_log FOR INSERT TO nexora_audit WITH CHECK (true);
GRANT EXECUTE ON FUNCTION ops.should_escalate(uuid, text) TO nexora_audit;
GRANT EXECUTE ON FUNCTION ops.check_alerts(numeric)       TO nexora_audit;

-- ---------------------------------------------------------------------
-- 6. nexora_ops_read (Proxy /api/ops/summary) — the 3 ops views only
-- ---------------------------------------------------------------------
GRANT USAGE ON SCHEMA ops TO nexora_ops_read;
GRANT SELECT ON ops.v_daily_cost, ops.v_daily_health, ops.v_recent_issues TO nexora_ops_read;

-- ---------------------------------------------------------------------
-- 7. nexora_knowledge_read (WF-4) — EXECUTE match_document_chunks only
-- ---------------------------------------------------------------------
GRANT USAGE ON SCHEMA public, extensions TO nexora_knowledge_read;
GRANT EXECUTE ON FUNCTION public.match_document_chunks(extensions.vector, integer, uuid) TO nexora_knowledge_read;

-- ---------------------------------------------------------------------
-- 8. nexora_ingest (WF-6) — read documents (to re-check the owner, 4.6),
--    update their status, write chunks ONLY through replace_document_chunks,
--    run the sweep. No sales, customers or other tables. No Storage (D4).
-- ---------------------------------------------------------------------
GRANT USAGE ON SCHEMA public, ops, extensions TO nexora_ingest;
GRANT SELECT ON public.documents TO nexora_ingest;
GRANT UPDATE (status, error_code, error_message, checksum, indexed_at, chunk_count)
      ON public.documents TO nexora_ingest;
DROP POLICY IF EXISTS ingest_read ON public.documents;
CREATE POLICY ingest_read   ON public.documents FOR SELECT TO nexora_ingest USING (true);
DROP POLICY IF EXISTS ingest_update ON public.documents;
CREATE POLICY ingest_update ON public.documents FOR UPDATE TO nexora_ingest USING (true) WITH CHECK (true);
GRANT EXECUTE ON FUNCTION public.replace_document_chunks(uuid, jsonb) TO nexora_ingest;
GRANT EXECUTE ON FUNCTION ops.sweep_stuck_documents()                TO nexora_ingest;

-- ---------------------------------------------------------------------
-- 9. nexora_memory (WF-1 chat memory, D6) — SELECT + INSERT only
-- ---------------------------------------------------------------------
GRANT USAGE ON SCHEMA public TO nexora_memory;
GRANT SELECT, INSERT ON public.n8n_chat_histories TO nexora_memory;
GRANT USAGE ON SEQUENCE public.n8n_chat_histories_id_seq TO nexora_memory;
DROP POLICY IF EXISTS memory_read ON public.n8n_chat_histories;
CREATE POLICY memory_read   ON public.n8n_chat_histories FOR SELECT TO nexora_memory USING (true);
DROP POLICY IF EXISTS memory_insert ON public.n8n_chat_histories;
CREATE POLICY memory_insert ON public.n8n_chat_histories FOR INSERT TO nexora_memory WITH CHECK (true);
