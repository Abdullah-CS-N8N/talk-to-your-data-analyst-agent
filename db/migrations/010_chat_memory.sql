-- =====================================================================
-- NEXORA — 010: chat memory table used by WF-1
-- Safe to run again. Run after 001-009. Additive only: no existing table,
-- row or grant is dropped.
--
-- Why: the exported WF-1 workflow reads and writes public.chat_memory, but
-- migrations 001-009 only create public.n8n_chat_histories (a different
-- shape, kept for compatibility). Without this table every chat request
-- failed at the node "Load Chat Memory".
--
-- Schema taken from the two WF-1 nodes (exact SQL):
--   Load Chat Memory : SELECT role, content, sql_used FROM public.chat_memory
--                      WHERE session_id = $1::uuid ORDER BY created_at DESC LIMIT 6;
--   Save Chat Memory : INSERT INTO public.chat_memory (session_id, role, content, sql_used)
--                      VALUES ($1::uuid, 'user', $2, NULL), ($1::uuid, 'assistant', $3, $4);
-- Plain INSERT (no ON CONFLICT, no RETURNING), so nexora_memory needs
-- SELECT + INSERT only: no UPDATE, no DELETE.
-- Both nodes use the n8n credential "Nexora Memory" (role nexora_memory).
-- =====================================================================

CREATE TABLE IF NOT EXISTS public.chat_memory (
    id          bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    session_id  uuid        NOT NULL,
    role        text        NOT NULL CHECK (role IN ('user', 'assistant')),
    content     text        NOT NULL,
    sql_used    text,
    created_at  timestamptz NOT NULL DEFAULT now()
);
COMMENT ON TABLE public.chat_memory IS
    'WF-1 conversation memory: last 6 messages per session are loaded for P-CLASSIFY and P-SQL. Deleted after 30 days (ops.apply_retention).';

-- "WHERE session_id = ... ORDER BY created_at DESC LIMIT 6"
CREATE INDEX IF NOT EXISTS chat_memory_session_created_idx ON public.chat_memory (session_id, created_at DESC);
-- retention scan
CREATE INDEX IF NOT EXISTS chat_memory_created_idx ON public.chat_memory (created_at);

-- Nobody by default; RLS on, like every other public table.
REVOKE ALL ON public.chat_memory FROM PUBLIC;
DO $$
DECLARE r text;
BEGIN
    FOREACH r IN ARRAY ARRAY['anon', 'authenticated'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
            EXECUTE format('REVOKE ALL ON public.chat_memory FROM %I', r);
        END IF;
    END LOOP;
END
$$;
ALTER TABLE public.chat_memory ENABLE ROW LEVEL SECURITY;

-- nexora_memory (WF-1): SELECT + INSERT only.
GRANT USAGE ON SCHEMA public TO nexora_memory;
GRANT SELECT, INSERT ON public.chat_memory TO nexora_memory;
DROP POLICY IF EXISTS chat_memory_read ON public.chat_memory;
CREATE POLICY chat_memory_read   ON public.chat_memory FOR SELECT TO nexora_memory USING (true);
DROP POLICY IF EXISTS chat_memory_insert ON public.chat_memory;
CREATE POLICY chat_memory_insert ON public.chat_memory FOR INSERT TO nexora_memory WITH CHECK (true);

-- Retention (contract 11.2): chat memory older than 30 days is deleted.
-- Same function as migration 006, extended to the new table. Return type unchanged.
CREATE OR REPLACE FUNCTION ops.apply_retention()
RETURNS TABLE (questions_cleared integer, memory_rows_deleted integer)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
    v_q  integer;
    v_m  integer;
    v_m2 integer;
BEGIN
    UPDATE public.audit_log
       SET question = NULL
     WHERE question IS NOT NULL
       AND created_at < now() - interval '30 days';
    GET DIAGNOSTICS v_q = ROW_COUNT;

    DELETE FROM public.n8n_chat_histories
     WHERE created_at < now() - interval '30 days';
    GET DIAGNOSTICS v_m = ROW_COUNT;

    DELETE FROM public.chat_memory
     WHERE created_at < now() - interval '30 days';
    GET DIAGNOSTICS v_m2 = ROW_COUNT;

    RETURN QUERY SELECT v_q, v_m + v_m2;
END;
$$;
REVOKE ALL ON FUNCTION ops.apply_retention() FROM PUBLIC;
