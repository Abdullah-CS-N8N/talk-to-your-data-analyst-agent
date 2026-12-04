-- =====================================================================
-- NEXORA — 006: functions and triggers
-- Contract: v1.4.1, sections 5.4, 5.5, 10.2, 10.3, 11.2, A.3 + D7, D8
--
-- Every SECURITY DEFINER function:
--   * sets search_path = '' and fully qualifies every name (no search_path attacks)
--   * has EXECUTE revoked from PUBLIC here, and granted per role in migration 007
-- =====================================================================

-- ---------------------------------------------------------------------
-- 1. RAG retrieval (WF-4) — owned OR shared; p_user_id NULL = shared only (no signed-in user)
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.match_document_chunks(
    query_embedding extensions.vector,
    match_count     integer,
    p_user_id       uuid
)
RETURNS TABLE (
    document_id  uuid,
    filename     text,
    page_number  integer,
    chunk_index  integer,
    content      text,
    similarity   double precision
)
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
    SELECT
        c.document_id,
        d.filename,
        c.page_number,
        c.chunk_index,
        c.content,
        1 - (c.embedding OPERATOR(extensions.<=>) query_embedding) AS similarity
    FROM public.document_chunks c
    JOIN public.documents       d ON d.id = c.document_id
    WHERE d.status = 'indexed'
      AND (
            d.visibility = 'shared'
         OR (p_user_id IS NOT NULL AND d.uploaded_by = p_user_id)
      )
    ORDER BY c.embedding OPERATOR(extensions.<=>) query_embedding
    LIMIT least(greatest(coalesce(match_count, 5), 1), 50);
$$;

COMMENT ON FUNCTION public.match_document_chunks(extensions.vector, integer, uuid) IS
    'WF-4 only. Top-K chunks from indexed documents that are shared or owned by p_user_id. NULL user = shared only. Max 50.';

-- ---------------------------------------------------------------------
-- 2. Re-index a document in ONE transaction (WF-6, contract 5.4)
-- p_chunks: JSON array of
--   {"chunk_index": 0, "page_number": 1, "content": "...", "embedding": [0.1, ...], "metadata": {...}}
-- Deletes old chunks, inserts the new ones, marks the document indexed.
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.replace_document_chunks(
    p_document_id uuid,
    p_chunks      jsonb
)
RETURNS integer
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
    v_status text;
    v_count  integer;
BEGIN
    IF p_chunks IS NULL OR jsonb_typeof(p_chunks) <> 'array' OR jsonb_array_length(p_chunks) = 0 THEN
        RAISE EXCEPTION 'p_chunks must be a non-empty JSON array' USING ERRCODE = '22023';
    END IF;

    -- Lock the document row so two runs cannot index the same document at once.
    SELECT d.status INTO v_status
    FROM public.documents d
    WHERE d.id = p_document_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'document % not found', p_document_id USING ERRCODE = 'P0002';
    END IF;

    IF v_status NOT IN ('uploaded', 'processing', 'indexed') THEN
        RAISE EXCEPTION 'document % has status %, cannot index', p_document_id, v_status USING ERRCODE = '22023';
    END IF;

    DELETE FROM public.document_chunks WHERE document_id = p_document_id;

    INSERT INTO public.document_chunks (document_id, chunk_index, page_number, content, embedding, metadata)
    SELECT
        p_document_id,
        (e->>'chunk_index')::integer,
        (e->>'page_number')::integer,
        e->>'content',
        (e->'embedding')::text::extensions.vector,
        coalesce(e->'metadata', '{}'::jsonb)
    FROM jsonb_array_elements(p_chunks) AS e;

    GET DIAGNOSTICS v_count = ROW_COUNT;

    UPDATE public.documents
       SET status        = 'indexed',
           indexed_at    = now(),
           chunk_count   = v_count,
           error_code    = NULL,
           error_message = NULL
     WHERE id = p_document_id;

    RETURN v_count;
END;
$$;

COMMENT ON FUNCTION public.replace_document_chunks(uuid, jsonb) IS
    'WF-6 only. Replaces all chunks of a document atomically and marks it indexed. Returns the chunk count.';

-- ---------------------------------------------------------------------
-- 3. Sweep (contract 5.4): documents stuck in processing > 10 minutes -> failed.
-- Called by an n8n schedule every 5 minutes (contract D11) with nexora_ingest.
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION ops.sweep_stuck_documents()
RETURNS integer
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
    v_count integer;
BEGIN
    UPDATE public.documents
       SET status        = 'failed',
           error_code    = 'PROCESSING_TIMEOUT',
           error_message = 'Processing took longer than 10 minutes.'
     WHERE status = 'processing'
       AND coalesce(processing_started_at, uploaded_at) < now() - interval '10 minutes';
    GET DIAGNOSTICS v_count = ROW_COUNT;
    RETURN v_count;
END;
$$;

COMMENT ON FUNCTION ops.sweep_stuck_documents() IS
    'Marks documents stuck in processing for more than 10 minutes as failed / PROCESSING_TIMEOUT. Returns how many.';

-- Keeps documents.processing_started_at in sync with the status.
CREATE OR REPLACE FUNCTION ops.documents_track_processing()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = ''
AS $$
BEGIN
    IF NEW.status = 'processing'
       AND (TG_OP = 'INSERT' OR OLD.status IS DISTINCT FROM 'processing') THEN
        NEW.processing_started_at := now();
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS documents_track_processing_trg ON public.documents;
CREATE TRIGGER documents_track_processing_trg
    BEFORE INSERT OR UPDATE OF status ON public.documents
    FOR EACH ROW EXECUTE FUNCTION ops.documents_track_processing();

-- ---------------------------------------------------------------------
-- 4. Escalation check (D7, contract 10.2) — called by WF-1 / WF-8 with nexora_audit
-- Returns one row: should_escalate + reason (NULL when false).
-- Rule 3 (user asks for a human) is decided by WF-1 from P-CLASSIFY.wants_human.
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION ops.should_escalate(
    p_session_id    uuid,
    p_workflow_name text
)
RETURNS TABLE (should_escalate boolean, reason text)
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
    v_failures integer := 0;
    v_last3    text[];
BEGIN
    -- Rule 1: the same workflow failed 3 times in the last 10 minutes
    IF p_workflow_name IS NOT NULL THEN
        SELECT count(*) INTO v_failures
        FROM public.audit_log l
        WHERE l.event_type    = 'workflow_error'
          AND l.workflow_name = p_workflow_name
          AND l.created_at   >= now() - interval '10 minutes';

        IF v_failures >= 3 THEN
            RETURN QUERY SELECT true, 'WORKFLOW_FAILED_3_TIMES_IN_10_MIN'::text;
            RETURN;
        END IF;
    END IF;

    -- Rule 2: the last 3 requests in this session were all UNSAFE_REQUEST or SQL_GUARD_REJECTED
    IF p_session_id IS NOT NULL THEN
        SELECT array_agg(x.error_code) INTO v_last3
        FROM (
            SELECT coalesce(l.error_code, 'NONE') AS error_code
            FROM public.audit_log l
            WHERE l.session_id = p_session_id
              AND l.event_type = 'chat_request'
            ORDER BY l.created_at DESC
            LIMIT 3
        ) x;

        IF coalesce(array_length(v_last3, 1), 0) = 3
           AND v_last3 <@ ARRAY['UNSAFE_REQUEST', 'SQL_GUARD_REJECTED']::text[] THEN
            RETURN QUERY SELECT true, 'SESSION_BLOCKED_3_TIMES_IN_A_ROW'::text;
            RETURN;
        END IF;
    END IF;

    RETURN QUERY SELECT false, NULL::text;
END;
$$;

-- ---------------------------------------------------------------------
-- 5. Alert check (D7, contract 10.3) — returns only the alerts that fired
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION ops.check_alerts(p_limit_usd numeric)
RETURNS TABLE (alert_code text, current_value numeric, threshold numeric)
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
    v_total  integer;
    v_failed integer;
    v_cost   numeric;
BEGIN
    -- Failed requests above 20% in the last hour
    SELECT count(*), count(*) FILTER (WHERE l.status = 'failed')
      INTO v_total, v_failed
    FROM public.audit_log l
    WHERE l.event_type = 'chat_request'
      AND l.created_at >= now() - interval '1 hour';

    IF v_total > 0 AND v_failed::numeric / v_total > 0.20 THEN
        RETURN QUERY SELECT 'FAILED_RATE_ABOVE_20_PCT_1H'::text,
                            round(v_failed::numeric / v_total, 4),
                            0.20::numeric;
    END IF;

    -- Today's cost (Africa/Cairo day) above DAILY_COST_LIMIT_USD
    IF p_limit_usd IS NOT NULL THEN
        SELECT coalesce(sum(l.usd_cost), 0) INTO v_cost
        FROM public.audit_log l
        WHERE (l.created_at AT TIME ZONE 'Africa/Cairo')::date
              = (now() AT TIME ZONE 'Africa/Cairo')::date;

        IF v_cost > p_limit_usd THEN
            RETURN QUERY SELECT 'DAILY_COST_ABOVE_LIMIT'::text, v_cost, p_limit_usd;
        END IF;
    END IF;
END;
$$;

-- ---------------------------------------------------------------------
-- 6. PII masking (contract 11.2) — second line of defence; n8n masks first.
-- Masks e-mails, Egyptian mobile numbers and international numbers (+.. / 00..).
-- Plain business numbers (prices, years, IDs) are left alone.
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION ops.mask_pii(p_text text)
RETURNS text
LANGUAGE sql
IMMUTABLE
SET search_path = ''
AS $$
    SELECT CASE WHEN p_text IS NULL THEN NULL ELSE
        regexp_replace(
            regexp_replace(
                regexp_replace(p_text,
                    '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', '[EMAIL]', 'g'),
                '(\+|\m00)[0-9][0-9 -]{7,16}[0-9]', '[PHONE]', 'g'),
            '\m(0|20)?1[0125][0-9]{8}\M', '[PHONE]', 'g')
    END;
$$;

-- ---------------------------------------------------------------------
-- 7. audit_log BEFORE INSERT trigger: masking + cost (D8)
-- SECURITY DEFINER because nexora_audit cannot read ops.model_prices.
-- usd_cost = tokens_in / 1M * input price + tokens_out / 1M * output price.
-- A model missing from ops.model_prices leaves usd_cost NULL (shows as 0 in reports).
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION ops.audit_log_before_insert()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
    v_in  numeric;
    v_out numeric;
BEGIN
    NEW.question := ops.mask_pii(NEW.question);
    NEW.sql_text := ops.mask_pii(NEW.sql_text);

    IF NEW.usd_cost IS NULL AND NEW.model IS NOT NULL THEN
        SELECT p.usd_per_1m_input, p.usd_per_1m_output
          INTO v_in, v_out
        FROM ops.model_prices p
        WHERE p.model = NEW.model;

        IF FOUND THEN
            NEW.usd_cost := round(
                coalesce(NEW.tokens_in, 0)  / 1000000.0 * v_in +
                coalesce(NEW.tokens_out, 0) / 1000000.0 * v_out, 6);
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS audit_log_before_insert_trg ON public.audit_log;
CREATE TRIGGER audit_log_before_insert_trg
    BEFORE INSERT ON public.audit_log
    FOR EACH ROW EXECUTE FUNCTION ops.audit_log_before_insert();

-- ---------------------------------------------------------------------
-- 8. Retention (D8, contract 11.2): after 30 days clear the question text
-- (the row stays for cost and health reports) and delete chat memory.
-- Scheduled by pg_cron in migration 008.
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION ops.apply_retention()
RETURNS TABLE (questions_cleared integer, memory_rows_deleted integer)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
    v_q integer;
    v_m integer;
BEGIN
    UPDATE public.audit_log
       SET question = NULL
     WHERE question IS NOT NULL
       AND created_at < now() - interval '30 days';
    GET DIAGNOSTICS v_q = ROW_COUNT;

    DELETE FROM public.n8n_chat_histories
     WHERE created_at < now() - interval '30 days';
    GET DIAGNOSTICS v_m = ROW_COUNT;

    RETURN QUERY SELECT v_q, v_m;
END;
$$;

-- ---------------------------------------------------------------------
-- Lock down EXECUTE: functions are executable by PUBLIC by default.
-- ---------------------------------------------------------------------
REVOKE ALL ON FUNCTION public.match_document_chunks(extensions.vector, integer, uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION public.replace_document_chunks(uuid, jsonb)                    FROM PUBLIC;
REVOKE ALL ON FUNCTION ops.sweep_stuck_documents()                                     FROM PUBLIC;
REVOKE ALL ON FUNCTION ops.should_escalate(uuid, text)                                 FROM PUBLIC;
REVOKE ALL ON FUNCTION ops.check_alerts(numeric)                                       FROM PUBLIC;
REVOKE ALL ON FUNCTION ops.mask_pii(text)                                              FROM PUBLIC;
REVOKE ALL ON FUNCTION ops.audit_log_before_insert()                                   FROM PUBLIC;
REVOKE ALL ON FUNCTION ops.apply_retention()                                           FROM PUBLIC;
REVOKE ALL ON FUNCTION ops.documents_track_processing()                                FROM PUBLIC;
