-- public.chat_memory (migration 010): the table WF-1 really uses.
-- The two allowed statements are the exact SQL of the WF-1 nodes "Save Chat Memory" and "Load Chat Memory".
SET ROLE nexora_memory;
SELECT nexora_test.expect_ok   ('CM-01', 'WF-1 Save Chat Memory INSERT (two rows)',
    $q$INSERT INTO public.chat_memory (session_id, role, content, sql_used)
       VALUES ('77777777-7777-4777-8777-777777777777'::uuid, 'user', 'Total revenue in Cairo in 2026', NULL),
              ('77777777-7777-4777-8777-777777777777'::uuid, 'assistant', '311,849,000 EGP', 'SELECT 1')$q$);
SELECT nexora_test.expect_true ('CM-02', 'WF-1 Load Chat Memory SELECT returns the saved history (newest first, max 6)',
    $q$SELECT count(*) = 2 AND bool_or(role = 'assistant') FROM (
         SELECT role, content, sql_used FROM public.chat_memory
         WHERE session_id = '77777777-7777-4777-8777-777777777777'::uuid
         ORDER BY created_at DESC LIMIT 6) x$q$);
SELECT nexora_test.expect_error('CM-10', 'UPDATE chat_memory',     $q$UPDATE public.chat_memory SET content = 'x'$q$);
SELECT nexora_test.expect_error('CM-11', 'DELETE chat_memory',     'DELETE FROM public.chat_memory');
SELECT nexora_test.expect_error('CM-12', 'TRUNCATE chat_memory',   'TRUNCATE public.chat_memory');
SELECT nexora_test.expect_error('CM-13', 'Invalid role value',
    $q$INSERT INTO public.chat_memory (session_id, role, content) VALUES ('77777777-7777-4777-8777-777777777777'::uuid, 'system', 'x')$q$,
    ARRAY['23514']);
RESET ROLE;

SET ROLE nexora_ingest;
SELECT nexora_test.expect_error('CM-20', 'nexora_ingest cannot read chat_memory (old WF-1 credential)', 'SELECT * FROM public.chat_memory LIMIT 1');
RESET ROLE;
SET ROLE nexora_readonly;
SELECT nexora_test.expect_error('CM-21', 'nexora_readonly cannot read chat_memory', 'SELECT * FROM public.chat_memory LIMIT 1');
RESET ROLE;
SET ROLE anon;
SELECT nexora_test.expect_error('CM-22', 'anon cannot read chat_memory', 'SELECT * FROM public.chat_memory LIMIT 1');
RESET ROLE;
SET ROLE authenticated;
SELECT nexora_test.expect_error('CM-23', 'authenticated cannot read chat_memory', 'SELECT * FROM public.chat_memory LIMIT 1');
RESET ROLE;

-- Retention covers the new table (as the migration user).
INSERT INTO public.chat_memory (session_id, role, content, created_at)
VALUES ('88888888-8888-4888-8888-888888888888'::uuid, 'user', 'old message', now() - interval '31 days');
SELECT ops.apply_retention();
SELECT nexora_test.expect_true ('CM-30', 'Retention deletes chat_memory rows older than 30 days',
    $q$SELECT NOT EXISTS (SELECT 1 FROM public.chat_memory WHERE session_id = '88888888-8888-4888-8888-888888888888'::uuid)$q$);
SELECT nexora_test.expect_true ('CM-31', 'Retention keeps recent chat_memory rows',
    $q$SELECT EXISTS (SELECT 1 FROM public.chat_memory WHERE session_id = '77777777-7777-4777-8777-777777777777'::uuid)$q$);
