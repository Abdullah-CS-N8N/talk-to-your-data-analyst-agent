-- nexora_memory (WF-1 chat memory, D6): SELECT + INSERT on n8n_chat_histories only
SET ROLE nexora_memory;
SELECT nexora_test.expect_ok   ('ME-01', 'INSERT a memory message',
    $q$INSERT INTO public.n8n_chat_histories (session_id, message) VALUES ('test-session', '{"type":"human","data":{"content":"hi"}}')$q$);
SELECT nexora_test.expect_ok   ('ME-02', 'SELECT memory messages',
    $q$SELECT * FROM public.n8n_chat_histories WHERE session_id = 'test-session'$q$);
SELECT nexora_test.expect_error('ME-10', 'UPDATE memory',                $q$UPDATE public.n8n_chat_histories SET message = '{}'$q$);
SELECT nexora_test.expect_error('ME-11', 'DELETE memory',                'DELETE FROM public.n8n_chat_histories');
SELECT nexora_test.expect_error('ME-12', 'SELECT public.audit_log',      'SELECT * FROM public.audit_log LIMIT 1');
SELECT nexora_test.expect_error('ME-13', 'SELECT public.sales',          'SELECT * FROM public.sales LIMIT 1');
SELECT nexora_test.expect_error('ME-14', 'CREATE TABLE in public (n8n node must not need it)',
    'CREATE TABLE public.n8n_other (id int)');
RESET ROLE;
