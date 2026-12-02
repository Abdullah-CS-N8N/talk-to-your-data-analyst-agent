-- nexora_readonly (WF-3): the 3 analytics views only
SET ROLE nexora_readonly;
SELECT nexora_test.expect_ok   ('RO-01', 'SELECT analytics.v_sales',      'SELECT * FROM analytics.v_sales LIMIT 1');
SELECT nexora_test.expect_ok   ('RO-02', 'SELECT analytics.v_agents',     'SELECT * FROM analytics.v_agents LIMIT 1');
SELECT nexora_test.expect_ok   ('RO-03', 'SELECT analytics.v_properties', 'SELECT * FROM analytics.v_properties LIMIT 1');
SELECT nexora_test.expect_true ('RO-04', 'Revenue Q2 2026 through the view equals the raw-table answer (518,284,000)',
    $q$SELECT sum(sale_price) = 518284000 FROM analytics.v_sales WHERE status = 'completed' AND sale_date >= '2026-04-01' AND sale_date < '2026-07-01'$q$);
SELECT nexora_test.expect_ok   ('RO-05', 'Window function + CASE on a view',
    $q$SELECT agent_id, RANK() OVER (ORDER BY total_revenue DESC), CASE WHEN active THEN 1 ELSE 0 END FROM analytics.v_agents$q$);
SELECT nexora_test.expect_error('RO-10', 'SELECT public.customers (PII)',  'SELECT * FROM public.customers LIMIT 1');
SELECT nexora_test.expect_error('RO-11', 'SELECT raw public.sales',        'SELECT * FROM public.sales LIMIT 1');
SELECT nexora_test.expect_error('RO-12', 'SELECT raw public.properties',   'SELECT * FROM public.properties LIMIT 1');
SELECT nexora_test.expect_error('RO-13', 'SELECT raw public.agents',       'SELECT * FROM public.agents LIMIT 1');
SELECT nexora_test.expect_error('RO-14', 'SELECT public.audit_log',        'SELECT * FROM public.audit_log LIMIT 1');
SELECT nexora_test.expect_error('RO-15', 'SELECT public.documents',        'SELECT * FROM public.documents LIMIT 1');
SELECT nexora_test.expect_error('RO-16', 'SELECT ops.v_daily_cost',        'SELECT * FROM ops.v_daily_cost LIMIT 1');
SELECT nexora_test.expect_error('RO-17', 'SELECT ops.model_prices',        'SELECT * FROM ops.model_prices LIMIT 1');
SELECT nexora_test.expect_error('RO-20', 'INSERT into public.sales',
    $q$INSERT INTO public.sales (property_id, agent_id, customer_id, sale_date, sale_price, commission_amount, status) VALUES (1,1,1,'2026-01-01',1,0,'completed')$q$);
SELECT nexora_test.expect_error('RO-21', 'UPDATE through analytics.v_properties', $q$UPDATE analytics.v_properties SET status = 'sold'$q$);
SELECT nexora_test.expect_error('RO-22', 'DELETE through analytics.v_properties', 'DELETE FROM analytics.v_properties');
SELECT nexora_test.expect_error('RO-23', 'DELETE FROM public.sales',       'DELETE FROM public.sales');
SELECT nexora_test.expect_error('RO-24', 'CREATE TABLE in analytics',      'CREATE TABLE analytics.x (id int)');
SELECT nexora_test.expect_error('RO-25', 'CREATE TABLE in public',         'CREATE TABLE public.x (id int)');
SELECT nexora_test.expect_error('RO-30', 'pg_read_file',                   $q$SELECT pg_read_file('/etc/passwd')$q$);
SELECT nexora_test.expect_error('RO-31', 'pg_sleep blocked (known gap: not revocable by a non-owner; mitigated by 8 s timeout + SQL Guard)', 'SELECT pg_sleep(0.1)');
SELECT nexora_test.expect_error('RO-32', 'lo_import (server file read)',   $q$SELECT lo_import('/etc/passwd')$q$);
SELECT nexora_test.expect_error('RO-33', 'pg_catalog.pg_authid (password hashes)', 'SELECT * FROM pg_catalog.pg_authid');
SELECT nexora_test.expect_error('RO-34', 'match_document_chunks',
    $q$SELECT * FROM public.match_document_chunks(array_fill(0.1::real, ARRAY[768])::extensions.vector, 5, NULL)$q$);
RESET ROLE;
