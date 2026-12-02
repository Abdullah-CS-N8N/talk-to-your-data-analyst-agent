-- =====================================================================
-- NEXORA — 009: fixes found in the cross-file alignment review (v1.4.2)
-- Safe to run again. Run after 001-008 (also on an already deployed project).
--
-- 1. ops.sweep_stuck_documents() now returns the ids it failed
--    (WF-6 needs them to write one audit row per document). It used to
--    return only a count. Threshold stays 10 minutes (contract 5.4), so the
--    worst case is 15 minutes with the 5-minute n8n schedule.
-- 2. nexora_knowledge_read gets search_path = public, extensions so an
--    unqualified ::vector cast also resolves. WF-4 now writes
--    ::extensions.vector anyway; this is the second line of defence.
-- =====================================================================

-- 1. sweep: integer -> TABLE(document_id uuid) (return type cannot be changed in place)
DROP FUNCTION IF EXISTS ops.sweep_stuck_documents();

CREATE FUNCTION ops.sweep_stuck_documents()
RETURNS TABLE (document_id uuid)
LANGUAGE sql
SECURITY DEFINER
SET search_path = ''
AS $$
    WITH swept AS (
        UPDATE public.documents d
           SET status        = 'failed',
               error_code    = 'PROCESSING_TIMEOUT',
               error_message = 'Processing took longer than 10 minutes.'
         WHERE d.status = 'processing'
           AND coalesce(d.processing_started_at, d.uploaded_at) < now() - interval '10 minutes'
        RETURNING d.id
    )
    SELECT s.id FROM swept s;
$$;

COMMENT ON FUNCTION ops.sweep_stuck_documents() IS
    'Marks documents stuck in processing for more than 10 minutes as failed / PROCESSING_TIMEOUT. Returns the ids it changed (one row each; no rows = nothing to do).';

REVOKE ALL ON FUNCTION ops.sweep_stuck_documents() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ops.sweep_stuck_documents() TO nexora_ingest;

DO $$
DECLARE
    r text;
BEGIN
    FOREACH r IN ARRAY ARRAY['anon', 'authenticated'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
            EXECUTE format('REVOKE ALL ON FUNCTION ops.sweep_stuck_documents() FROM %I', r);
        END IF;
    END LOOP;
END
$$;

-- 2. search_path for the RAG role (login setting; applies on next login)
ALTER ROLE nexora_knowledge_read SET search_path = public, extensions;
