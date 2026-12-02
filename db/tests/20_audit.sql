-- nexora_audit (WF-1/3/6/7/8): INSERT on audit_log only + D7 functions
SET ROLE nexora_audit;
SELECT nexora_test.expect_ok   ('AU-01', 'INSERT a chat_request row',
    $q$INSERT INTO public.audit_log (id, request_id, session_id, channel, event_type, actor, status, question, duration_ms)
       VALUES ('99999999-0000-4000-8000-000000000001', gen_random_uuid(), gen_random_uuid(), 'web', 'chat_request', 'test-user', 'completed',
               'Revenue Q2? call me on 01012345678 or test.user@example.com', 1200)$q$);
SELECT nexora_test.expect_ok   ('AU-02', 'INSERT an llm_call row with tokens (cost trigger)',
    $q$INSERT INTO public.audit_log (id, channel, event_type, actor, model, tokens_in, tokens_out)
       VALUES ('99999999-0000-4000-8000-000000000002', 'web', 'llm_call', 'test-user', 'nexora_test_model', 1000000, 500000)$q$);
SELECT nexora_test.expect_error('AU-10', 'INSERT ... RETURNING id',
    $q$INSERT INTO public.audit_log (id, channel, event_type, actor) VALUES (gen_random_uuid(), 'system', 'digest', 'system') RETURNING id$q$);
SELECT nexora_test.expect_error('AU-11', 'INSERT ... ON CONFLICT DO UPDATE',
    $q$INSERT INTO public.audit_log (id, channel, event_type, actor) VALUES ('99999999-0000-4000-8000-000000000001', 'system', 'digest', 'system')
       ON CONFLICT (id) DO UPDATE SET actor = 'x'$q$);
SELECT nexora_test.expect_error('AU-12', 'SELECT public.audit_log',        'SELECT * FROM public.audit_log LIMIT 1');
SELECT nexora_test.expect_error('AU-13', 'UPDATE public.audit_log',        $q$UPDATE public.audit_log SET actor = 'x'$q$);
SELECT nexora_test.expect_error('AU-14', 'DELETE FROM public.audit_log',   'DELETE FROM public.audit_log');
SELECT nexora_test.expect_error('AU-15', 'SELECT ops.model_prices',        'SELECT * FROM ops.model_prices');
SELECT nexora_test.expect_error('AU-16', 'SELECT public.sales',            'SELECT * FROM public.sales LIMIT 1');
SELECT nexora_test.expect_error('AU-17', 'SELECT analytics.v_sales',       'SELECT * FROM analytics.v_sales LIMIT 1');
SELECT nexora_test.expect_ok   ('AU-20', 'EXECUTE ops.should_escalate',     $q$SELECT * FROM ops.should_escalate(gen_random_uuid(), 'WF-3')$q$);
SELECT nexora_test.expect_ok   ('AU-21', 'EXECUTE ops.check_alerts',        'SELECT * FROM ops.check_alerts(10)');
SELECT nexora_test.expect_error('AU-22', 'EXECUTE ops.apply_retention',     'SELECT * FROM ops.apply_retention()');
RESET ROLE;
