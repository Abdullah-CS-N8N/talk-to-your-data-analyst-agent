-- Supabase Data API roles (anon, authenticated): must see NOTHING of NEXORA.
-- Skipped automatically when the roles do not exist (plain Postgres).
DO $$
DECLARE r text;
BEGIN
    FOREACH r IN ARRAY ARRAY['anon', 'authenticated'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) AND pg_has_role(current_user, r, 'SET') THEN
            EXECUTE format('SET LOCAL ROLE %I', r);
            PERFORM nexora_test.expect_error('API-' || r || '-1', 'SELECT public.sales',     'SELECT * FROM public.sales LIMIT 1');
            PERFORM nexora_test.expect_error('API-' || r || '-2', 'SELECT public.customers', 'SELECT * FROM public.customers LIMIT 1');
            PERFORM nexora_test.expect_error('API-' || r || '-3', 'SELECT public.audit_log', 'SELECT * FROM public.audit_log LIMIT 1');
            PERFORM nexora_test.expect_error('API-' || r || '-4', 'SELECT analytics.v_sales','SELECT * FROM analytics.v_sales LIMIT 1');
            PERFORM nexora_test.expect_error('API-' || r || '-5', 'RPC match_document_chunks',
                $q$SELECT * FROM public.match_document_chunks(array_fill(0.1::real, ARRAY[768])::extensions.vector, 5, NULL)$q$);
            PERFORM nexora_test.expect_error('API-' || r || '-6', 'RPC replace_document_chunks',
                $q$SELECT public.replace_document_chunks('dddddddd-0000-4000-8000-00000000000d', '[]')$q$);
            RESET ROLE;
        END IF;
    END LOOP;
END $$;
