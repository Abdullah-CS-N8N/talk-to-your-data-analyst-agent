-- nexora_knowledge_read (WF-4): match_document_chunks only, owner/shared rules
SET ROLE nexora_knowledge_read;
SELECT nexora_test.expect_true ('KR-01', 'User A sees own private + shared docs, never B private or failed docs',
    $q$SELECT array_agg(filename ORDER BY filename) = ARRAY['private_a.pdf','shared_policy.pdf']
       FROM public.match_document_chunks(array_fill(0.1::real, ARRAY[768])::extensions.vector, 10, '11111111-1111-4111-8111-111111111111')$q$);
SELECT nexora_test.expect_true ('KR-02', 'NULL user (no signed-in user) sees shared docs only',
    $q$SELECT array_agg(filename ORDER BY filename) = ARRAY['shared_policy.pdf']
       FROM public.match_document_chunks(array_fill(0.1::real, ARRAY[768])::extensions.vector, 10, NULL)$q$);
SELECT nexora_test.expect_true ('KR-03', 'Unknown user sees shared docs only',
    $q$SELECT array_agg(filename ORDER BY filename) = ARRAY['shared_policy.pdf']
       FROM public.match_document_chunks(array_fill(0.1::real, ARRAY[768])::extensions.vector, 10, gen_random_uuid())$q$);
SELECT nexora_test.expect_error('KR-10', 'SELECT public.documents',       'SELECT * FROM public.documents LIMIT 1');
SELECT nexora_test.expect_error('KR-11', 'SELECT public.document_chunks', 'SELECT * FROM public.document_chunks LIMIT 1');
SELECT nexora_test.expect_error('KR-12', 'SELECT public.sales',           'SELECT * FROM public.sales LIMIT 1');
SELECT nexora_test.expect_error('KR-13', 'SELECT public.customers',       'SELECT * FROM public.customers LIMIT 1');
SELECT nexora_test.expect_error('KR-14', 'replace_document_chunks (write)',
    $q$SELECT public.replace_document_chunks('dddddddd-0000-4000-8000-00000000000d', '[{"chunk_index":0,"page_number":1,"content":"x","embedding":[0.1]}]')$q$);
SELECT nexora_test.expect_error('KR-15', 'UPDATE public.documents',       $q$UPDATE public.documents SET visibility = 'shared'$q$);
RESET ROLE;
