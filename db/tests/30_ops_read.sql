-- nexora_ops_read (Proxy, Monitoring page): the 3 ops views only
SET ROLE nexora_ops_read;
SELECT nexora_test.expect_ok   ('OP-01', 'SELECT ops.v_daily_cost',    'SELECT * FROM ops.v_daily_cost');
SELECT nexora_test.expect_ok   ('OP-02', 'SELECT ops.v_daily_health',  'SELECT * FROM ops.v_daily_health');
SELECT nexora_test.expect_ok   ('OP-03', 'SELECT ops.v_recent_issues', 'SELECT * FROM ops.v_recent_issues');
SELECT nexora_test.expect_error('OP-10', 'SELECT public.audit_log (raw)', 'SELECT * FROM public.audit_log LIMIT 1');
SELECT nexora_test.expect_error('OP-11', 'SELECT analytics.v_sales',     'SELECT * FROM analytics.v_sales LIMIT 1');
SELECT nexora_test.expect_error('OP-12', 'SELECT public.customers',      'SELECT * FROM public.customers LIMIT 1');
SELECT nexora_test.expect_error('OP-13', 'SELECT ops.model_prices',      'SELECT * FROM ops.model_prices');
SELECT nexora_test.expect_error('OP-14', 'INSERT into public.audit_log',
    $q$INSERT INTO public.audit_log (id, channel, event_type, actor) VALUES (gen_random_uuid(), 'system', 'digest', 'system')$q$);
RESET ROLE;
