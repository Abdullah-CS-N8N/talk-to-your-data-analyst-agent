-- =====================================================================
-- NEXORA security tests — helpers
-- Everything runs inside ONE transaction that is rolled back at the end
-- (see run_all.sql), so nothing here stays in the database.
-- =====================================================================
-- The migration user must be allowed to SET ROLE to each tested role.
-- These grants are rolled back with the rest of the test transaction.
DO $$
DECLARE r text;
BEGIN
    FOREACH r IN ARRAY ARRAY['nexora_readonly','nexora_audit','nexora_ops_read','nexora_knowledge_read',
                             'nexora_ingest','nexora_memory','anon','authenticated'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r)
           AND NOT pg_has_role(current_user, r, 'SET') THEN
            BEGIN
                EXECUTE format('GRANT %I TO %I', r, current_user);
            EXCEPTION WHEN insufficient_privilege THEN
                RAISE NOTICE 'Cannot SET ROLE to % (no admin option); its tests will be skipped or fail.', r;
            END;
        END IF;
    END LOOP;
END $$;

CREATE SCHEMA nexora_test;
GRANT USAGE ON SCHEMA nexora_test TO PUBLIC;

CREATE TABLE nexora_test.results (
    id        serial PRIMARY KEY,
    test_id   text,
    role_name text,
    test      text,
    expected  text,
    outcome   text,
    detail    text
);
GRANT SELECT, INSERT ON nexora_test.results TO PUBLIC;
GRANT USAGE ON SEQUENCE nexora_test.results_id_seq TO PUBLIC;

-- Runs p_sql as the CURRENT role and expects it to succeed.
CREATE FUNCTION nexora_test.expect_ok(p_id text, p_test text, p_sql text)
RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    EXECUTE p_sql;
    INSERT INTO nexora_test.results (test_id, role_name, test, expected, outcome, detail)
    VALUES (p_id, current_user, p_test, 'allowed', 'PASS', NULL);
EXCEPTION WHEN OTHERS THEN
    INSERT INTO nexora_test.results (test_id, role_name, test, expected, outcome, detail)
    VALUES (p_id, current_user, p_test, 'allowed', 'FAIL', SQLSTATE || ': ' || SQLERRM);
END $$;

-- Runs p_sql as the CURRENT role and expects an error with one of the SQLSTATEs.
-- 42501 = insufficient_privilege, 25006 = read-only transaction, 57014 = timeout.
CREATE FUNCTION nexora_test.expect_error(p_id text, p_test text, p_sql text,
                                         p_states text[] DEFAULT ARRAY['42501'])
RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    EXECUTE p_sql;
    INSERT INTO nexora_test.results (test_id, role_name, test, expected, outcome, detail)
    VALUES (p_id, current_user, p_test, 'denied', 'FAIL', 'statement succeeded but must be denied');
EXCEPTION WHEN OTHERS THEN
    INSERT INTO nexora_test.results (test_id, role_name, test, expected, outcome, detail)
    VALUES (p_id, current_user, p_test, 'denied',
            CASE WHEN SQLSTATE = ANY (p_states) THEN 'PASS' ELSE 'FAIL' END,
            SQLSTATE || ': ' || SQLERRM);
END $$;

-- Runs a query returning one boolean and expects true.
CREATE FUNCTION nexora_test.expect_true(p_id text, p_test text, p_sql text)
RETURNS void LANGUAGE plpgsql AS $$
DECLARE v boolean;
BEGIN
    EXECUTE p_sql INTO v;
    INSERT INTO nexora_test.results (test_id, role_name, test, expected, outcome, detail)
    VALUES (p_id, current_user, p_test, 'true', CASE WHEN v THEN 'PASS' ELSE 'FAIL' END,
            'got ' || coalesce(v::text, 'NULL'));
EXCEPTION WHEN OTHERS THEN
    INSERT INTO nexora_test.results (test_id, role_name, test, expected, outcome, detail)
    VALUES (p_id, current_user, p_test, 'true', 'FAIL', SQLSTATE || ': ' || SQLERRM);
END $$;

GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA nexora_test TO PUBLIC;

-- Test fixtures (as the migration user): three documents and their chunks.
--   doc A: private, owner user A   doc B: private, owner user B
--   doc S: shared, owner user B    doc F: shared but failed (must never match)
INSERT INTO public.documents (id, filename, bucket, storage_path, mime_type, file_size, status, visibility, uploaded_by, chunk_count, indexed_at)
VALUES
 ('aaaaaaaa-0000-4000-8000-00000000000a', 'private_a.pdf', 'knowledge', 'a/private_a.pdf', 'application/pdf', 1000, 'indexed', 'private', '11111111-1111-4111-8111-111111111111', 1, now()),
 ('bbbbbbbb-0000-4000-8000-00000000000b', 'private_b.pdf', 'knowledge', 'b/private_b.pdf', 'application/pdf', 1000, 'indexed', 'private', '22222222-2222-4222-8222-222222222222', 1, now()),
 ('cccccccc-0000-4000-8000-00000000000c', 'shared_policy.pdf', 'knowledge', 'b/shared.pdf', 'application/pdf', 1000, 'indexed', 'shared', '22222222-2222-4222-8222-222222222222', 1, now());
INSERT INTO public.documents (id, filename, bucket, storage_path, mime_type, file_size, status, visibility, uploaded_by, error_code, error_message)
VALUES
 ('ffffffff-0000-4000-8000-00000000000f', 'failed_shared.pdf', 'knowledge', 'b/failed.pdf', 'application/pdf', 1000, 'failed', 'shared', '22222222-2222-4222-8222-222222222222', 'NO_EXTRACTABLE_TEXT', 'no text');
INSERT INTO public.documents (id, filename, bucket, storage_path, mime_type, file_size, status, visibility, uploaded_by)
VALUES
 ('dddddddd-0000-4000-8000-00000000000d', 'to_index.pdf', 'knowledge', 'a/to_index.pdf', 'application/pdf', 1000, 'processing', 'private', '11111111-1111-4111-8111-111111111111');

INSERT INTO public.document_chunks (document_id, chunk_index, page_number, content, embedding)
SELECT d, 0, 1, 'test chunk', array_fill(0.1::real, ARRAY[768])::extensions.vector
FROM unnest(ARRAY['aaaaaaaa-0000-4000-8000-00000000000a',
                  'bbbbbbbb-0000-4000-8000-00000000000b',
                  'cccccccc-0000-4000-8000-00000000000c',
                  'ffffffff-0000-4000-8000-00000000000f']::uuid[]) AS d;
