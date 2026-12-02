-- =====================================================================
-- NEXORA — 004: database roles (least privilege)
-- Contract: v1.4.1, section 6.4 + D4, D6, D7
--
-- Roles are created WITHOUT a password on purpose (no secrets in Git).
-- Set each password by hand after running the migrations (see README):
--   ALTER ROLE nexora_readonly PASSWORD '<CHANGE_ME>';
-- Privileges are granted in migration 007.
-- =====================================================================

DO $$
DECLARE
    r text;
BEGIN
    -- Login roles: one per workflow / credential
    FOREACH r IN ARRAY ARRAY[
        'nexora_readonly',        -- WF-3 Safe Executor   -> SUPABASE_DB_READONLY_URL
        'nexora_audit',           -- WF-1/3/6/7/8         -> SUPABASE_AUDIT_URL
        'nexora_ops_read',        -- Proxy, Monitoring    -> SUPABASE_OPS_READ_URL
        'nexora_knowledge_read',  -- WF-4 Knowledge Agent -> SUPABASE_KNOWLEDGE_READ_URL
        'nexora_ingest',          -- WF-6 Ingestion       -> SUPABASE_INGEST_URL
        'nexora_memory'           -- WF-1 chat memory     -> SUPABASE_MEMORY_URL (D6)
    ] LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
            EXECUTE format('CREATE ROLE %I LOGIN NOINHERIT NOCREATEDB NOCREATEROLE NOREPLICATION', r);
        END IF;
    END LOOP;

    -- Owner of the analytics / ops views. Cannot log in.
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'nexora_views_owner') THEN
        CREATE ROLE nexora_views_owner NOLOGIN NOINHERIT;
    END IF;
END
$$;

-- The migration user must be able to hand views over to nexora_views_owner.
DO $$
BEGIN
    EXECUTE format('GRANT nexora_views_owner TO %I', current_user);
EXCEPTION WHEN duplicate_object THEN NULL;
END
$$;

-- Session settings. NOTE: these apply when the role LOGS IN, not after SET ROLE.
ALTER ROLE nexora_readonly SET statement_timeout = '8s';
ALTER ROLE nexora_readonly SET default_transaction_read_only = on;
ALTER ROLE nexora_readonly SET search_path = analytics;
ALTER ROLE nexora_readonly SET idle_in_transaction_session_timeout = '30s';

ALTER ROLE nexora_audit          SET statement_timeout = '5s';
ALTER ROLE nexora_ops_read       SET statement_timeout = '10s';
ALTER ROLE nexora_ops_read       SET default_transaction_read_only = on;
ALTER ROLE nexora_knowledge_read SET statement_timeout = '10s';
ALTER ROLE nexora_knowledge_read SET default_transaction_read_only = on;
ALTER ROLE nexora_ingest         SET statement_timeout = '60s';
ALTER ROLE nexora_memory         SET statement_timeout = '5s';
